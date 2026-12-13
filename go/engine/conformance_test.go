package engine

import (
	"encoding/json"
	"errors"
	"reflect"
	"strconv"
	"testing"

	"github.com/StoneSongInn/stonesong-sdk/go/internal/conformance"
	"github.com/StoneSongInn/stonesong-sdk/go/rng"
	"github.com/StoneSongInn/stonesong-sdk/go/specerr"
)

// checkSpecError compares err with the expected code, position, and subject.
func checkSpecError(t *testing.T, err error, want *conformance.ErrorCase) {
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

// runCase checks the outcome of action against an expected result or error.
func runCase(t *testing.T, want any, wantErr *conformance.ErrorCase, action func() (any, error)) {
	t.Helper()
	got, err := action()
	if wantErr != nil {
		checkSpecError(t, err, wantErr)
		return
	}
	if err != nil {
		t.Fatal(err)
	}
	if g, w := conformance.Normalize(t, got), conformance.Normalize(t, want); !reflect.DeepEqual(g, w) {
		t.Errorf("result =\n%v\nwant\n%v", g, w)
	}
}

func modifiersFromMaps(raw []map[string]any) ([]*Modifier, error) {
	modifiers := make([]*Modifier, len(raw))
	for i, m := range raw {
		modifier, err := ModifierFromMap(m)
		if err != nil {
			return nil, err
		}
		modifiers[i] = modifier
	}
	return modifiers, nil
}

func TestModifierVectors(t *testing.T) {
	var cases []struct {
		Name   string `json:"name"`
		Target struct {
			Name string   `json:"name"`
			Tags []string `json:"tags"`
		} `json:"target"`
		Base      int64                  `json:"base"`
		Modifiers []map[string]any       `json:"modifiers"`
		Variables map[string]int64       `json:"variables"`
		Result    any                    `json:"result"`
		Error     *conformance.ErrorCase `json:"error"`
	}
	conformance.LoadNumbers(t, "engine/modifiers.json", &cases)
	for _, tc := range cases {
		t.Run(tc.Name, func(t *testing.T) {
			runCase(t, tc.Result, tc.Error, func() (any, error) {
				modifiers, err := modifiersFromMaps(tc.Modifiers)
				if err != nil {
					return nil, err
				}
				return ApplyModifiers(Target{Name: tc.Target.Name, Tags: tc.Target.Tags}, tc.Base, modifiers, tc.Variables)
			})
		})
	}
}

func TestStatVectors(t *testing.T) {
	var cases []struct {
		Name      string                 `json:"name"`
		StatBlock map[string]any         `json:"stat_block"`
		Modifiers []map[string]any       `json:"modifiers"`
		Result    any                    `json:"result"`
		Error     *conformance.ErrorCase `json:"error"`
	}
	conformance.LoadNumbers(t, "engine/stats.json", &cases)
	for _, tc := range cases {
		t.Run(tc.Name, func(t *testing.T) {
			runCase(t, tc.Result, tc.Error, func() (any, error) {
				block, err := StatBlockFromMap(tc.StatBlock)
				if err != nil {
					return nil, err
				}
				modifiers, err := modifiersFromMaps(tc.Modifiers)
				if err != nil {
					return nil, err
				}
				outcomes, err := block.Resolve(modifiers)
				if err != nil {
					return nil, err
				}
				return map[string]any{"stats": outcomes}, nil
			})
		})
	}
}

func TestResourceVectors(t *testing.T) {
	var cases []struct {
		Name       string                 `json:"name"`
		Resource   map[string]any         `json:"resource"`
		Operations []map[string]any       `json:"operations"`
		Result     any                    `json:"result"`
		Error      *conformance.ErrorCase `json:"error"`
	}
	conformance.LoadNumbers(t, "engine/resources.json", &cases)
	for _, tc := range cases {
		t.Run(tc.Name, func(t *testing.T) {
			runCase(t, tc.Result, tc.Error, func() (any, error) {
				resource, err := ResourceFromMap(tc.Resource)
				if err != nil {
					return nil, err
				}
				initial := resource.Current()
				changes := []ResourceChange{}
				for _, operation := range tc.Operations {
					if len(operation) != 1 {
						t.Fatalf("operation %v must have one key", operation)
					}
					for kind, raw := range operation {
						amount, err := strconv.ParseInt(string(raw.(json.Number)), 10, 64)
						if err != nil {
							return nil, specerr.New(specerr.InvalidAmount, specerr.NoPosition)
						}
						var change ResourceChange
						switch kind {
						case "change":
							change, err = resource.Change(amount)
						case "set":
							change, err = resource.Set(amount)
						default:
							t.Fatalf("unknown operation %q", kind)
						}
						if err != nil {
							return nil, err
						}
						changes = append(changes, change)
					}
				}
				return map[string]any{"initial": initial, "changes": changes}, nil
			})
		})
	}
}

func TestCheckVectors(t *testing.T) {
	var cases []struct {
		Name    string                 `json:"name"`
		Request map[string]any         `json:"request"`
		Seed    uint64                 `json:"seed"`
		Result  any                    `json:"result"`
		Error   *conformance.ErrorCase `json:"error"`
	}
	conformance.LoadNumbers(t, "engine/checks.json", &cases)
	for _, tc := range cases {
		t.Run(tc.Name, func(t *testing.T) {
			runCase(t, tc.Result, tc.Error, func() (any, error) {
				request, err := CheckRequestFromMap(tc.Request)
				if err != nil {
					return nil, err
				}
				return ResolveCheck(request, rng.NewXoshiro128StarStar(tc.Seed))
			})
		})
	}
}

func TestDamageVectors(t *testing.T) {
	var cases []struct {
		Name    string                 `json:"name"`
		Request map[string]any         `json:"request"`
		Seed    uint64                 `json:"seed"`
		Result  any                    `json:"result"`
		Error   *conformance.ErrorCase `json:"error"`
	}
	conformance.LoadNumbers(t, "engine/damage.json", &cases)
	for _, tc := range cases {
		t.Run(tc.Name, func(t *testing.T) {
			runCase(t, tc.Result, tc.Error, func() (any, error) {
				request, err := DamageRequestFromMap(tc.Request)
				if err != nil {
					return nil, err
				}
				return ResolveDamage(request, rng.NewXoshiro128StarStar(tc.Seed))
			})
		})
	}
}
