package dice

import (
	"errors"
	"reflect"
	"slices"
	"testing"

	"github.com/ashahide/tabletopsdk/go/internal/conformance"
	"github.com/ashahide/tabletopsdk/go/rng"
	"github.com/ashahide/tabletopsdk/go/specerr"
)

func checkError(t *testing.T, err error, want *conformance.ErrorCase) {
	t.Helper()
	var specErr *specerr.Error
	if !errors.As(err, &specErr) {
		t.Fatalf("error = %v, want %s", err, want.Code)
	}
	if string(specErr.Code) != want.Code || (want.Position != nil && specErr.Position != *want.Position) {
		t.Fatalf("error = %s at %d, want %s at %v", specErr.Code, specErr.Position, want.Code, *want.Position)
	}
}

func shorten(s string) string {
	if len(s) > 60 {
		return s[:60]
	}
	return s
}

func TestParseVectors(t *testing.T) {
	var cases []struct {
		Expression string                 `json:"expression"`
		Canonical  string                 `json:"canonical"`
		Error      *conformance.ErrorCase `json:"error"`
	}
	conformance.Load(t, "dice/parse.json", &cases)
	for _, tc := range cases {
		t.Run(shorten(tc.Expression), func(t *testing.T) {
			expr, err := Parse(tc.Expression)
			if tc.Error != nil {
				checkError(t, err, tc.Error)
				return
			}
			if err != nil {
				t.Fatal(err)
			}
			if got := expr.Canonical(); got != tc.Canonical {
				t.Errorf("canonical = %q, want %q", got, tc.Canonical)
			}
		})
	}
}

func TestEvaluateVectors(t *testing.T) {
	var cases []struct {
		Expression string                 `json:"expression"`
		Seed       uint64                 `json:"seed"`
		Variables  map[string]int64       `json:"variables"`
		Result     map[string]any         `json:"result"`
		Error      *conformance.ErrorCase `json:"error"`
	}
	conformance.Load(t, "dice/evaluate.json", &cases)
	for _, tc := range cases {
		t.Run(tc.Expression, func(t *testing.T) {
			expr, err := Parse(tc.Expression)
			if err != nil {
				t.Fatal(err)
			}
			result, err := expr.Evaluate(rng.NewXoshiro128StarStar(tc.Seed), tc.Variables)
			if tc.Error != nil {
				checkError(t, err, tc.Error)
				return
			}
			if err != nil {
				t.Fatal(err)
			}
			got := conformance.Normalize(t, result)
			want := conformance.Normalize(t, tc.Result)
			if !reflect.DeepEqual(got, want) {
				t.Errorf("result =\n%v\nwant\n%v", got, want)
			}
		})
	}
}

func TestVariablesSortedAndUnique(t *testing.T) {
	expr, err := Parse("max(level, b) + a + level")
	if err != nil {
		t.Fatal(err)
	}
	if got, want := expr.Variables(), []string{"a", "b", "level"}; !slices.Equal(got, want) {
		t.Errorf("Variables() = %v, want %v", got, want)
	}
}

func TestEvaluateRejectsOutOfRangeVariable(t *testing.T) {
	expr, _ := Parse("x")
	_, err := expr.Evaluate(rng.NewXoshiro128StarStar(0), map[string]int64{"x": rng.MaxSafeInteger + 1})
	var specErr *specerr.Error
	if !errors.As(err, &specErr) || specErr.Code != specerr.InvalidVariable || specErr.Position != specerr.NoPosition {
		t.Fatalf("error = %v, want invalid_variable without position", err)
	}
}

func TestRollDefaultsToSystemRandom(t *testing.T) {
	result, err := Roll("3d6", nil, nil)
	if err != nil {
		t.Fatal(err)
	}
	if result.Total < 3 || result.Total > 18 {
		t.Errorf("total %d out of range", result.Total)
	}
}

func TestErrorMessage(t *testing.T) {
	_, err := Parse("1 +")
	if got, want := err.Error(), "unexpected end at position 3"; got != want {
		t.Errorf("message = %q, want %q", got, want)
	}
}

func TestStringPreservesInput(t *testing.T) {
	expr, _ := Parse(" 2d6 + 1 ")
	if expr.String() != " 2d6 + 1 " || expr.Text() != " 2d6 + 1 " {
		t.Errorf("String() = %q", expr.String())
	}
}
