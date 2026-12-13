// Package conformance loads the shared test vectors in spec/conformance/ for
// this module's tests.
package conformance

import (
	"bytes"
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"reflect"
	"runtime"
	"testing"

	"github.com/StoneSongInn/stonesong-sdk/go/specerr"
)

// Dir is the absolute path of spec/conformance/.
func Dir() string {
	_, file, _, _ := runtime.Caller(0)
	return filepath.Join(filepath.Dir(file), "..", "..", "..", "spec", "conformance")
}

// Load decodes the cases of spec/conformance/<relative> into cases, which
// must be a pointer to a slice.
func Load(t *testing.T, relative string, cases any) {
	t.Helper()
	data, err := os.ReadFile(filepath.Join(Dir(), filepath.FromSlash(relative)))
	if err != nil {
		t.Fatalf("reading vectors: %v", err)
	}
	var file struct {
		Cases json.RawMessage `json:"cases"`
	}
	if err := json.Unmarshal(data, &file); err != nil {
		t.Fatalf("decoding %s: %v", relative, err)
	}
	if err := json.Unmarshal(file.Cases, cases); err != nil {
		t.Fatalf("decoding cases in %s: %v", relative, err)
	}
}

// LoadNumbers is like Load, but numbers decoded into interface values become
// json.Number rather than float64, so large integers stay exact.
func LoadNumbers(t *testing.T, relative string, cases any) {
	t.Helper()
	data, err := os.ReadFile(filepath.Join(Dir(), filepath.FromSlash(relative)))
	if err != nil {
		t.Fatalf("reading vectors: %v", err)
	}
	var file struct {
		Cases json.RawMessage `json:"cases"`
	}
	if err := json.Unmarshal(data, &file); err != nil {
		t.Fatalf("decoding %s: %v", relative, err)
	}
	decoder := json.NewDecoder(bytes.NewReader(file.Cases))
	decoder.UseNumber()
	if err := decoder.Decode(cases); err != nil {
		t.Fatalf("decoding cases in %s: %v", relative, err)
	}
}

// Normalize round-trips v through JSON so values of different Go types with
// the same JSON form compare equal.
func Normalize(t *testing.T, v any) any {
	t.Helper()
	data, err := json.Marshal(v)
	if err != nil {
		t.Fatalf("encoding: %v", err)
	}
	var out any
	if err := json.Unmarshal(data, &out); err != nil {
		t.Fatalf("decoding: %v", err)
	}
	return out
}

// ErrorCase is the expected error of a failing case.
type ErrorCase struct {
	Code     string  `json:"code"`
	Position *int    `json:"position"`
	Subject  *string `json:"subject"`
}

// CheckError compares err with the expected code, position, and subject.
func CheckError(t *testing.T, err error, want *ErrorCase) {
	t.Helper()
	var specErr *specerr.Error
	if !errors.As(err, &specErr) {
		t.Fatalf("error = %v, want %s", err, want.Code)
	}
	wantPosition := specerr.NoPosition
	if want.Position != nil {
		wantPosition = *want.Position
	}
	wantSubject := ""
	if want.Subject != nil {
		wantSubject = *want.Subject
	}
	if string(specErr.Code) != want.Code || specErr.Position != wantPosition || specErr.Subject != wantSubject {
		t.Fatalf("error = (%s, %d, %q), want (%s, %d, %q)",
			specErr.Code, specErr.Position, specErr.Subject, want.Code, wantPosition, wantSubject)
	}
}

// RunCase checks the outcome of action against an expected result or, if
// wantErr is not nil, an expected error. Results are compared in JSON form.
func RunCase(t *testing.T, want any, wantErr *ErrorCase, action func() (any, error)) {
	t.Helper()
	got, err := action()
	if wantErr != nil {
		CheckError(t, err, wantErr)
		return
	}
	if err != nil {
		t.Fatal(err)
	}
	if g, w := Normalize(t, got), Normalize(t, want); !reflect.DeepEqual(g, w) {
		t.Errorf("result =\n%v\nwant\n%v", g, w)
	}
}

// LoadFileNumbers decodes the whole file spec/conformance/<relative> into v,
// with numbers in interface values decoded as json.Number.
func LoadFileNumbers(t *testing.T, relative string, v any) {
	t.Helper()
	data, err := os.ReadFile(filepath.Join(Dir(), filepath.FromSlash(relative)))
	if err != nil {
		t.Fatalf("reading vectors: %v", err)
	}
	decoder := json.NewDecoder(bytes.NewReader(data))
	decoder.UseNumber()
	if err := decoder.Decode(v); err != nil {
		t.Fatalf("decoding %s: %v", relative, err)
	}
}
