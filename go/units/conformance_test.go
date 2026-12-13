package units

import (
	"encoding/json"
	"math"
	"strconv"
	"testing"

	"github.com/StoneSongInn/stonesong-sdk/go/engine"
	"github.com/StoneSongInn/stonesong-sdk/go/internal/conformance"
	"github.com/StoneSongInn/stonesong-sdk/go/rng"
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
	case "add_condition":
		return unit.AddCondition(op["name"].(string))
	case "remove_condition":
		return unit.RemoveCondition(op["name"].(string)), nil
	case "active_conditions":
		return unit.ActiveConditions(), nil
	case "effective_tags":
		return unit.EffectiveTags(), nil
	case "check":
		opts := CheckCallOptions{Source: rng.NewXoshiro128StarStar(uint64(vectorInt(t, op["seed"])))}
		if raw, present := op["target_number"]; present && raw != nil {
			target := vectorInt(t, raw)
			opts.TargetNumber = &target
		}
		return unit.Check(op["check"].(string), opts)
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

func TestConditionVectors(t *testing.T) {
	var file struct {
		Template map[string]any `json:"template"`
		Cases    []struct {
			Name       string                 `json:"name"`
			Template   map[string]any         `json:"template"`
			Unit       map[string]any         `json:"unit"`
			Operations []map[string]any       `json:"operations"`
			Result     any                    `json:"result"`
			Error      *conformance.ErrorCase `json:"error"`
		} `json:"cases"`
	}
	conformance.LoadFileNumbers(t, "units/conditions.json", &file)
	if len(file.Cases) == 0 {
		t.Fatal("no cases")
	}
	for _, tc := range file.Cases {
		t.Run(tc.Name, func(t *testing.T) {
			conformance.RunCase(t, tc.Result, tc.Error, func() (any, error) {
				template := file.Template
				if tc.Template != nil {
					template = tc.Template
				}
				unit, err := makeUnit(template, tc.Unit)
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

// modifierList creates modifiers from decoded maps.
func modifierList(raw []map[string]any) ([]*engine.Modifier, error) {
	out := make([]*engine.Modifier, 0, len(raw))
	for _, spec := range raw {
		modifier, err := engine.ModifierFromMap(spec)
		if err != nil {
			return nil, err
		}
		out = append(out, modifier)
	}
	return out, nil
}

func TestActionVectors(t *testing.T) {
	var file struct {
		Template map[string]any `json:"template"`
		Cases    []struct {
			Name   string         `json:"name"`
			Actor  map[string]any `json:"actor"`
			Target map[string]any `json:"target"`
			Act    struct {
				Name      string           `json:"name"`
				Modifiers []map[string]any `json:"modifiers"`
				Variables map[string]any   `json:"variables"`
			} `json:"act"`
			Seed   uint64                 `json:"seed"`
			Result any                    `json:"result"`
			Error  *conformance.ErrorCase `json:"error"`
		} `json:"cases"`
	}
	conformance.LoadFileNumbers(t, "units/actions.json", &file)
	template, err := UnitTemplateFromMap(file.Template)
	if err != nil {
		t.Fatal(err)
	}
	for _, tc := range file.Cases {
		t.Run(tc.Name, func(t *testing.T) {
			conformance.RunCase(t, tc.Result, tc.Error, func() (any, error) {
				actor, err := UnitFromMap(tc.Actor, template, nil)
				if err != nil {
					return nil, err
				}
				target, err := UnitFromMap(tc.Target, template, nil)
				if err != nil {
					return nil, err
				}
				opts := ActCallOptions{Source: rng.NewXoshiro128StarStar(tc.Seed)}
				if opts.Modifiers, err = modifierList(tc.Act.Modifiers); err != nil {
					return nil, err
				}
				if tc.Act.Variables != nil {
					opts.Variables = map[string]int64{}
					for key, raw := range tc.Act.Variables {
						opts.Variables[key] = vectorInt(t, raw)
					}
				}
				result, err := actor.Act(tc.Act.Name, target, opts)
				if err != nil {
					return nil, err
				}
				resolution, err := target.Resolve()
				if err != nil {
					return nil, err
				}
				out := conformance.Normalize(t, result).(map[string]any)
				out["target_resources"] = resolution.Resources
				return out, nil
			})
		})
	}
}

func TestDamageVectors(t *testing.T) {
	var file struct {
		Template map[string]any `json:"template"`
		Cases    []struct {
			Name     string                 `json:"name"`
			Template map[string]any         `json:"template"`
			Unit     map[string]any         `json:"unit"`
			Calls    []any                  `json:"calls"`
			Result   any                    `json:"result"`
			Error    *conformance.ErrorCase `json:"error"`
		} `json:"cases"`
	}
	conformance.LoadFileNumbers(t, "units/damage.json", &file)
	for _, tc := range file.Cases {
		t.Run(tc.Name, func(t *testing.T) {
			conformance.RunCase(t, tc.Result, tc.Error, func() (any, error) {
				template := file.Template
				if tc.Template != nil {
					template = tc.Template
				}
				unit, err := makeUnit(template, tc.Unit)
				if err != nil {
					return nil, err
				}
				results := []any{}
				for _, call := range tc.Calls {
					// A call is a list of instances or {instances, tags}.
					rawInstances, opts := call, DamageCallOptions{}
					if m, ok := call.(map[string]any); ok {
						rawInstances = m["instances"]
						for _, tag := range m["tags"].([]any) {
							opts.Tags = append(opts.Tags, tag.(string))
						}
					}
					instances, err := DamageInstancesFromAny(rawInstances)
					if err != nil {
						// The missing damage entry and the tags are checked
						// before the instances: report those first. The case
						// ends in an error, so the probe's effects are moot.
						if _, probe := unit.TakeDamage(nil, opts); probe != nil {
							return nil, probe
						}
						return nil, err
					}
					result, err := unit.TakeDamage(instances, opts)
					if err != nil {
						return nil, err
					}
					results = append(results, result)
				}
				resolution, err := unit.Resolve()
				if err != nil {
					return nil, err
				}
				return map[string]any{
					"results":              results,
					"hit_points":           resolution.Resources["hit_points"].Current,
					"temporary_hit_points": resolution.Resources["temporary_hit_points"].Current,
				}, nil
			})
		})
	}
}
