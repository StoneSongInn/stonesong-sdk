package srd52_test

import (
	"reflect"
	"testing"

	"github.com/ashahide/tabletopsdk/go/engine"
	"github.com/ashahide/tabletopsdk/go/internal/conformance"
	"github.com/ashahide/tabletopsdk/go/rng"
	"github.com/ashahide/tabletopsdk/go/rulesets"
	"github.com/ashahide/tabletopsdk/go/rulesets/srd52"
	"github.com/ashahide/tabletopsdk/go/units"
)

func compose(t *testing.T) *rulesets.Ruleset {
	t.Helper()
	ruleset, err := rulesets.DefaultRegistry().Compose("srd52")
	if err != nil {
		t.Fatal(err)
	}
	return ruleset
}

// makeUnit creates {"ready_made": name} as Unit(name, name), or unit data
// with CreateUnit.
func makeUnit(t *testing.T, ruleset *rulesets.Ruleset, data map[string]any) *units.Unit {
	t.Helper()
	var unit *units.Unit
	var err error
	if name, ok := data["ready_made"].(string); ok {
		unit, err = ruleset.Unit(name, name)
	} else {
		unit, err = ruleset.CreateUnit(data)
	}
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
			intake, err := target.TakeDamage(instances)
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

// TestInstallAddsOneHookAtHookOrder brackets each affected stage with marker
// hooks at HookOrder and HookOrder+1, registered first. Ties run in
// registration order, so after Install the stage runs [default, marker at
// HookOrder, srd52, marker at HookOrder+1] exactly when Install added one hook
// there, at order HookOrder.
func TestInstallAddsOneHookAtHookOrder(t *testing.T) {
	var log []string
	mark := func(name string) func() error {
		return func() error { log = append(log, name); return nil }
	}
	pipelines := units.NewPipelines()
	for _, order := range []int{srd52.HookOrder, srd52.HookOrder + 1} {
		check, damage, intake := mark("check"), mark("damage"), mark("intake")
		pipelines.Check.AddHook(engine.Modify, func(*engine.Resolution) error { return check() }, order)
		pipelines.Check.AddHook(engine.Evaluate, func(*engine.Resolution) error { return check() }, order)
		pipelines.Damage.AddHook(engine.Modify, func(*engine.DamageResolution) error { return damage() }, order)
		pipelines.Intake.AddHook(units.Adjust, func(*units.IntakeResolution) error { return intake() }, order)
	}
	srd52.Install(pipelines)

	counts := map[string]int{}
	for _, stage := range engine.Stages {
		counts["check."+string(stage)] = len(pipelines.Check.Hooks(stage))
		counts["damage."+string(stage)] = len(pipelines.Damage.Hooks(stage))
	}
	for _, stage := range units.IntakeStages {
		counts["intake."+string(stage)] = len(pipelines.Intake.Hooks(stage))
	}
	want := map[string]int{ // default, markers, and srd52 on affected stages
		"check.build": 1, "check.modify": 4, "check.roll": 1, "check.evaluate": 4, "check.finalize": 1,
		"damage.build": 1, "damage.modify": 4, "damage.roll": 1, "damage.evaluate": 1, "damage.finalize": 1,
		"intake.adjust": 4, "intake.apply": 1,
	}
	if !reflect.DeepEqual(counts, want) {
		t.Fatalf("hook counts = %v, want %v", counts, want)
	}

	// Index 2 must be the srd52 hook (logs nothing); 1 and 3 the markers.
	request, err := engine.NewCheckRequest("c", "1d20", engine.CheckOptions{})
	if err != nil {
		t.Fatal(err)
	}
	unit, err := units.NewUnit("u", units.UnitOptions{})
	if err != nil {
		t.Fatal(err)
	}
	for _, stage := range []engine.Stage{engine.Modify, engine.Evaluate} {
		hooks := pipelines.Check.Hooks(stage)
		for i, wantLog := range map[int]int{1: 1, 2: 0, 3: 1} {
			log = nil
			r := &engine.Resolution{Request: request, BaseExpression: "1d20", Tags: map[string]struct{}{}}
			if err := hooks[i](r); err != nil || len(log) != wantLog {
				t.Errorf("check %s hook %d: log %v, err %v", stage, i, log, err)
			}
		}
	}
	damageHooks := pipelines.Damage.Hooks(engine.Modify)
	intakeHooks := pipelines.Intake.Hooks(units.Adjust)
	for i, wantLog := range map[int]int{1: 1, 2: 0, 3: 1} {
		log = nil
		if err := damageHooks[i](&engine.DamageResolution{Tags: map[string]struct{}{}}); err != nil || len(log) != wantLog {
			t.Errorf("damage modify hook %d: log %v, err %v", i, log, err)
		}
		log = nil
		if err := intakeHooks[i](&units.IntakeResolution{Unit: unit, Tags: map[string]struct{}{}}); err != nil || len(log) != wantLog {
			t.Errorf("intake adjust hook %d: log %v, err %v", i, log, err)
		}
	}
}
