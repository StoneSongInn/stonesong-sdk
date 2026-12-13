package units

import (
	"encoding/json"
	"math"
	"strconv"
	"testing"

	"github.com/ashahide/tabletopsdk/go/engine"
	"github.com/ashahide/tabletopsdk/go/internal/conformance"
	"github.com/ashahide/tabletopsdk/go/rng"
)

// vectorInt converts a vector number to int64. A number that is not an
// integer becomes math.MaxInt64, which is outside the safe range, so the
// implementation reports it through its own validation, after resolution.
func vectorInt(t *testing.T, raw any) int64 {
	t.Helper()
	number, ok := raw.(json.Number)
	if !ok {
		t.Fatalf("expected a number, got %v", raw)
	}
	value, err := strconv.ParseInt(string(number), 10, 64)
	if err != nil {
		return math.MaxInt64
	}
	return value
}

func makeUnit(template, unit map[string]any) (*Unit, error) {
	tmpl, err := UnitTemplateFromMap(template)
	if err != nil {
		return nil, err
	}
	return UnitFromMap(unit, tmpl, nil)
}

func TestResolveVectors(t *testing.T) {
	var cases []struct {
		Name     string                 `json:"name"`
		Template map[string]any         `json:"template"`
		Unit     map[string]any         `json:"unit"`
		Result   any                    `json:"result"`
		Error    *conformance.ErrorCase `json:"error"`
	}
	conformance.LoadNumbers(t, "units/resolve.json", &cases)
	for _, tc := range cases {
		t.Run(tc.Name, func(t *testing.T) {
			conformance.RunCase(t, tc.Result, tc.Error, func() (any, error) {
				unit, err := makeUnit(tc.Template, tc.Unit)
				if err != nil {
					return nil, err
				}
				return unit.Resolve()
			})
		})
	}
}

func runOperation(t *testing.T, unit *Unit, op map[string]any) (any, error) {
	t.Helper()
	switch op["op"] {
	case "resolve":
		return unit.Resolve()
	case "variables":
		return unit.Variables()
	case "change_resource":
		return unit.ChangeResource(op["resource"].(string), vectorInt(t, op["amount"]))
	case "set_resource":
		return unit.SetResource(op["resource"].(string), vectorInt(t, op["amount"]))
	case "add_modifier":
		modifier, err := engine.ModifierFromMap(op["modifier"].(map[string]any))
		if err != nil {
			return nil, err
		}
		return nil, unit.AddModifier(modifier)
	case "remove_modifier":
		return unit.RemoveModifier(op["id"].(string)), nil
	}
	t.Fatalf("unknown operation %v", op["op"])
	return nil, nil
}

func TestOperationVectors(t *testing.T) {
	var file struct {
		Template map[string]any `json:"template"`
		Cases    []struct {
			Name       string                 `json:"name"`
			Unit       map[string]any         `json:"unit"`
			Operations []map[string]any       `json:"operations"`
			Result     any                    `json:"result"`
			Error      *conformance.ErrorCase `json:"error"`
		} `json:"cases"`
	}
	conformance.LoadFileNumbers(t, "units/operations.json", &file)
	for _, tc := range file.Cases {
		t.Run(tc.Name, func(t *testing.T) {
			conformance.RunCase(t, tc.Result, tc.Error, func() (any, error) {
				unit, err := makeUnit(file.Template, tc.Unit)
				if err != nil {
					return nil, err
				}
				results := []any{}
				for _, op := range tc.Operations {
					result, err := runOperation(t, unit, op)
					if err != nil {
						return nil, err
					}
					results = append(results, result)
				}
				return map[string]any{"results": results, "unit": unit.ToMap()}, nil
			})
		})
	}
}

func TestCheckVectors(t *testing.T) {
	var file struct {
		Template map[string]any `json:"template"`
		Cases    []struct {
			Name  string         `json:"name"`
			Unit  map[string]any `json:"unit"`
			Check struct {
				Name         string           `json:"name"`
				TargetNumber any              `json:"target_number"`
				Modifiers    []map[string]any `json:"modifiers"`
				Variables    map[string]any   `json:"variables"`
			} `json:"check"`
			Seed   uint64                 `json:"seed"`
			Result any                    `json:"result"`
			Error  *conformance.ErrorCase `json:"error"`
		} `json:"cases"`
	}
	conformance.LoadFileNumbers(t, "units/checks.json", &file)
	for _, tc := range file.Cases {
		t.Run(tc.Name, func(t *testing.T) {
			conformance.RunCase(t, tc.Result, tc.Error, func() (any, error) {
				unit, err := makeUnit(file.Template, tc.Unit)
				if err != nil {
					return nil, err
				}
				opts := CheckCallOptions{Source: rng.NewXoshiro128StarStar(tc.Seed)}
				if tc.Check.TargetNumber != nil {
					target := vectorInt(t, tc.Check.TargetNumber)
					opts.TargetNumber = &target
				}
				for _, raw := range tc.Check.Modifiers {
					modifier, err := engine.ModifierFromMap(raw)
					if err != nil {
						return nil, err
					}
					opts.Modifiers = append(opts.Modifiers, modifier)
				}
				if tc.Check.Variables != nil {
					opts.Variables = map[string]int64{}
					for key, raw := range tc.Check.Variables {
						opts.Variables[key] = vectorInt(t, raw)
					}
				}
				return unit.Check(tc.Check.Name, opts)
			})
		})
	}
}
