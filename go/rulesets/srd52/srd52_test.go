package srd52_test

import (
	"reflect"
	"testing"

	"github.com/StoneSongInn/stonesong-sdk/go/engine"
	"github.com/StoneSongInn/stonesong-sdk/go/internal/conformance"
	"github.com/StoneSongInn/stonesong-sdk/go/rng"
	"github.com/StoneSongInn/stonesong-sdk/go/rulesets"
	"github.com/StoneSongInn/stonesong-sdk/go/rulesets/srd52"
	"github.com/StoneSongInn/stonesong-sdk/go/units"
)

func compose(t *testing.T) *rulesets.Ruleset {
	t.Helper()
	ruleset, err := rulesets.DefaultRegistry().Compose("srd52")
	if err != nil {
		t.Fatal(err)
	}
	return ruleset
}

// makeUnit creates {"ready_made": name, "conditions"?: [names]} as
// Unit(name, name) then AddCondition for each listed condition, or unit data
// with CreateUnit.
func makeUnit(t *testing.T, ruleset *rulesets.Ruleset, data map[string]any) *units.Unit {
	t.Helper()
	var unit *units.Unit
	var err error
	if name, ok := data["ready_made"].(string); ok {
		unit, err = ruleset.Unit(name, name)
		if err != nil {
			t.Fatal(err)
		}
		conditions, _ := data["conditions"].([]any)
		for _, condition := range conditions {
			if _, err := unit.AddCondition(condition.(string)); err != nil {
				t.Fatal(err)
			}
		}
		return unit
	}
	unit, err = ruleset.CreateUnit(data)
	if err != nil {
		t.Fatal(err)
	}
	return unit
}

func modifiers(t *testing.T, raw []map[string]any) []*engine.Modifier {
	t.Helper()
	out := make([]*engine.Modifier, 0, len(raw))
	for _, m := range raw {
		modifier, err := engine.ModifierFromMap(m)
		if err != nil {
			t.Fatal(err)
		}
		out = append(out, modifier)
	}
	return out
}

// listedVariables returns the unit's values of the stats listed in want.
func listedVariables(t *testing.T, unit *units.Unit, want map[string]any) map[string]any {
	t.Helper()
	values, err := unit.Variables()
	if err != nil {
		t.Fatal(err)
	}
	got := make(map[string]any, len(want))
	for name := range want {
		value, ok := values[name]
		if !ok {
			t.Fatalf("no stat %s", name)
		}
		got[name] = value
	}
	return got
}

func compare(t *testing.T, got, want any) {
	t.Helper()
	if g, w := conformance.Normalize(t, got), conformance.Normalize(t, want); !reflect.DeepEqual(g, w) {
		t.Errorf("result =\n%v\nwant\n%v", g, w)
	}
}

func TestTemplateVectors(t *testing.T) {
	var file struct {
		Template map[string]any `json:"template"`
		Cases    []struct {
			Name   string         `json:"name"`
			Unit   map[string]any `json:"unit"`
			Result struct {
				Variables map[string]any `json:"variables"`
			} `json:"result"`
		} `json:"cases"`
	}
	conformance.LoadFileNumbers(t, "rulesets/srd52/template.json", &file)
	ruleset := compose(t)
	compare(t, ruleset.Template().ToMap(), file.Template)
	for _, tc := range file.Cases {
		t.Run(tc.Name, func(t *testing.T) {
			unit := makeUnit(t, ruleset, tc.Unit)
			compare(t, listedVariables(t, unit, tc.Result.Variables), tc.Result.Variables)
		})
	}
}

func TestUnitVectors(t *testing.T) {
	var cases []struct {
		Name   string `json:"name"`
		Result struct {
			Variables map[string]any `json:"variables"`
			Actions   []string       `json:"actions"`
		} `json:"result"`
	}
	conformance.LoadNumbers(t, "rulesets/srd52/units.json", &cases)
	ruleset := compose(t)
	for _, tc := range cases {
		t.Run(tc.Name, func(t *testing.T) {
			unit := makeUnit(t, ruleset, map[string]any{"ready_made": tc.Name})
			compare(t, listedVariables(t, unit, tc.Result.Variables), tc.Result.Variables)
			actions := []string{}
			for _, action := range unit.Actions() {
				actions = append(actions, action.Name())
			}
			if !reflect.DeepEqual(actions, tc.Result.Actions) {
				t.Errorf("actions = %v, want %v", actions, tc.Result.Actions)
			}
		})
	}
}

func TestCheckVectors(t *testing.T) {
	var cases []struct {
		Name  string         `json:"name"`
		Unit  map[string]any `json:"unit"`
		Check struct {
			Name         string           `json:"name"`
			TargetNumber *int64           `json:"target_number"`
			Modifiers    []map[string]any `json:"modifiers"`
		} `json:"check"`
		Seed   uint64 `json:"seed"`
		Result any    `json:"result"`
	}
	conformance.LoadNumbers(t, "rulesets/srd52/checks.json", &cases)
	ruleset := compose(t)
	for _, tc := range cases {
		t.Run(tc.Name, func(t *testing.T) {
			result, err := makeUnit(t, ruleset, tc.Unit).Check(tc.Check.Name, units.CheckCallOptions{
				TargetNumber: tc.Check.TargetNumber,
				Modifiers:    modifiers(t, tc.Check.Modifiers),
				Source:       rng.NewXoshiro128StarStar(tc.Seed),
			})
			if err != nil {
				t.Fatal(err)
			}
			compare(t, result, tc.Result)
		})
	}
}

func TestActionVectors(t *testing.T) {
	var cases []struct {
		Name   string         `json:"name"`
		Actor  map[string]any `json:"actor"`
		Target map[string]any `json:"target"`
		Act    struct {
			Name      string           `json:"name"`
			Modifiers []map[string]any `json:"modifiers"`
		} `json:"act"`
		Seed   uint64 `json:"seed"`
		Result any    `json:"result"`
	}
	conformance.LoadNumbers(t, "rulesets/srd52/actions.json", &cases)
	ruleset := compose(t)
	for _, tc := range cases {
		t.Run(tc.Name, func(t *testing.T) {
			actor, target := makeUnit(t, ruleset, tc.Actor), makeUnit(t, ruleset, tc.Target)
			result, err := actor.Act(tc.Act.Name, target, units.ActCallOptions{
				Modifiers: modifiers(t, tc.Act.Modifiers),
				Source:    rng.NewXoshiro128StarStar(tc.Seed),
			})
			if err != nil {
				t.Fatal(err)
			}
			resolution, err := target.Resolve()
			if err != nil {
				t.Fatal(err)
			}
			got, ok := conformance.Normalize(t, result).(map[string]any)
			if !ok {
				t.Fatalf("result = %v", result)
			}
			got["target_resources"] = resolution.Resources
			compare(t, got, tc.Result)
		})
	}
}

func TestDamageVectors(t *testing.T) {
	var cases []struct {
		Name      string         `json:"name"`
		Target    map[string]any `json:"target"`
		Instances any            `json:"instances"`
		Tags      []string       `json:"tags"`
		Seed      *uint64        `json:"seed"`
		Result    any            `json:"result"`
	}
	conformance.LoadNumbers(t, "rulesets/srd52/damage.json", &cases)
	ruleset := compose(t)
	for _, tc := range cases {
		t.Run(tc.Name, func(t *testing.T) {
			target := makeUnit(t, ruleset, tc.Target)
			instances, err := units.DamageInstancesFromAny(tc.Instances)
			if err != nil {
				t.Fatal(err)
			}
			opts := units.DamageCallOptions{Tags: tc.Tags}
			if tc.Seed != nil {
				opts.Source = rng.NewXoshiro128StarStar(*tc.Seed)
			}
			intake, err := target.TakeDamage(instances, opts)
			if err != nil {
				t.Fatal(err)
			}
			resolution, err := target.Resolve()
			if err != nil {
				t.Fatal(err)
			}
			compare(t, map[string]any{
				"intake":               intake,
				"hit_points":           resolution.Resources["hit_points"].Current,
				"temporary_hit_points": resolution.Resources["temporary_hit_points"].Current,
			}, tc.Result)
		})
	}
}

func TestConditionVectors(t *testing.T) {
	var cases []struct {
		Name       string                 `json:"name"`
		Unit       map[string]any         `json:"unit"`
		Operations []map[string]any       `json:"operations"`
		Result     any                    `json:"result"`
		Error      *conformance.ErrorCase `json:"error"`
	}
	conformance.LoadNumbers(t, "rulesets/srd52/conditions.json", &cases)
	if len(cases) == 0 {
		t.Fatal("no cases")
	}
	ruleset := compose(t)
	for _, tc := range cases {
		t.Run(tc.Name, func(t *testing.T) {
			conformance.RunCase(t, tc.Result, tc.Error, func() (any, error) {
				unit := makeUnit(t, ruleset, tc.Unit)
				results := []any{}
				for _, op := range tc.Operations {
					var result any
					var err error
					switch op["op"] {
					case "add_condition":
						result, err = unit.AddCondition(op["name"].(string))
					case "remove_condition":
						result = unit.RemoveCondition(op["name"].(string))
					case "active_conditions":
						result = unit.ActiveConditions()
					case "effective_tags":
						result = unit.EffectiveTags()
					default:
						t.Fatalf("unknown operation %v", op["op"])
					}
					if err != nil {
						return nil, err
					}
					results = append(results, result)
				}
				return map[string]any{"results": results}, nil
			})
		})
	}
}

// TestInstallHookOrders brackets each srd52 hook's order o with marker
// hooks at o and o+1, registered first. Ties run in registration order, so
// after Install each affected stage runs [default, then for each srd52
// order: marker, srd52 hook, marker] exactly when Install added one hook at
// each listed order and none elsewhere.
func TestInstallHookOrders(t *testing.T) {
	var log []string
	pipelines := units.NewPipelines()
	orders := map[string][]int{
		"check.modify":   {srd52.HookOrder},
		"check.evaluate": {srd52.HookOrder, srd52.AutomaticFailureOrder, srd52.AutomaticCriticalOrder},
		"damage.modify":  {srd52.HookOrder},
		"intake.adjust":  {srd52.HookOrder},
		"intake.apply":   {srd52.HookOrder},
	}
	mark := func() error { log = append(log, "marker"); return nil }
	for key, list := range orders {
		for _, base := range list {
			for _, order := range []int{base, base + 1} {
				switch key {
				case "check.modify":
					pipelines.Check.AddHook(engine.Modify, func(*engine.Resolution) error { return mark() }, order)
				case "check.evaluate":
					pipelines.Check.AddHook(engine.Evaluate, func(*engine.Resolution) error { return mark() }, order)
				case "damage.modify":
					pipelines.Damage.AddHook(engine.Modify, func(*engine.DamageResolution) error { return mark() }, order)
				case "intake.adjust":
					pipelines.Intake.AddHook(units.Adjust, func(*units.IntakeResolution) error { return mark() }, order)
				case "intake.apply":
					pipelines.Intake.AddHook(units.Apply, func(*units.IntakeResolution) error { return mark() }, order)
				}
			}
		}
	}
	srd52.Install(pipelines)

	request, err := engine.NewCheckRequest("c", "1d20", engine.CheckOptions{})
	if err != nil {
		t.Fatal(err)
	}
	unit, err := units.NewUnit("u", units.UnitOptions{})
	if err != nil {
		t.Fatal(err)
	}
	// run calls every hook of a stage after the default; each marker logs and
	// each srd52 hook (given state it ignores) does not.
	run := func(key string, n int, call func(i int) error) {
		t.Helper()
		want := 1 + 3*len(orders[key])
		if n != want {
			t.Errorf("%s: %d hooks, want %d", key, n, want)
			return
		}
		for i := 1; i < n; i++ {
			log = nil
			wantLog := 1
			if i%3 == 2 {
				wantLog = 0
			}
			if err := call(i); err != nil || len(log) != wantLog {
				t.Errorf("%s hook %d: log %v, err %v", key, i, log, err)
			}
		}
	}
	for _, stage := range engine.Stages {
		key := "check." + string(stage)
		hooks := pipelines.Check.Hooks(stage)
		if _, affected := orders[key]; !affected {
			if len(hooks) != 1 {
				t.Errorf("%s: %d hooks, want 1", key, len(hooks))
			}
		} else {
			run(key, len(hooks), func(i int) error {
				return hooks[i](&engine.Resolution{Request: request, BaseExpression: "1d20", Tags: map[string]struct{}{}})
			})
		}
		key = "damage." + string(stage)
		damageHooks := pipelines.Damage.Hooks(stage)
		if _, affected := orders[key]; !affected {
			if len(damageHooks) != 1 {
				t.Errorf("%s: %d hooks, want 1", key, len(damageHooks))
			}
		} else {
			run(key, len(damageHooks), func(i int) error {
				return damageHooks[i](&engine.DamageResolution{Tags: map[string]struct{}{}})
			})
		}
	}
	for _, stage := range units.IntakeStages {
		key := "intake." + string(stage)
		hooks := pipelines.Intake.Hooks(stage)
		run(key, len(hooks), func(i int) error {
			return hooks[i](&units.IntakeResolution{Unit: unit, Tags: map[string]struct{}{}})
		})
	}
}
