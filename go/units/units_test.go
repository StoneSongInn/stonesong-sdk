package units

import (
	"errors"
	"reflect"
	"slices"
	"testing"

	"github.com/StoneSongInn/stonesong-sdk/go/dice"
	"github.com/StoneSongInn/stonesong-sdk/go/engine"
	"github.com/StoneSongInn/stonesong-sdk/go/internal/conformance"
	"github.com/StoneSongInn/stonesong-sdk/go/rng"
	"github.com/StoneSongInn/stonesong-sdk/go/specerr"
)

// must returns value, panicking (and so failing the test) if err is not nil.
func must[T any](value T, err error) T {
	if err != nil {
		panic(err)
	}
	return value
}

func specError(t *testing.T, err error) *specerr.Error {
	t.Helper()
	var specErr *specerr.Error
	if !errors.As(err, &specErr) {
		t.Fatalf("error = %v, want a *specerr.Error", err)
	}
	return specErr
}

func wantError(t *testing.T, err error, code specerr.Code, subject string) {
	t.Helper()
	if e := specError(t, err); e.Code != code || e.Subject != subject {
		t.Fatalf("error = (%s, %q), want (%s, %q)", e.Code, e.Subject, code, subject)
	}
}

func testTemplate(t *testing.T) *UnitTemplate {
	t.Helper()
	return must(NewUnitTemplate(
		[]*engine.Stat{must(engine.NewBaseStat("level", 2))},
		[]*ResourceDefinition{must(NewResourceDefinition("hit_points", "8 + level * 5", "0"))},
		[]*CheckDefinition{must(NewCheckDefinition("save", "1d20 + level", CheckDefinitionOptions{Tags: []string{"save"}}))},
	))
}

func TestTypedTemplateMatchesFromMap(t *testing.T) {
	data := testTemplate(t).ToMap()
	loaded := must(UnitTemplateFromMap(data))
	if g, w := conformance.Normalize(t, loaded.ToMap()), conformance.Normalize(t, data); !reflect.DeepEqual(g, w) {
		t.Errorf("ToMap() = %v, want %v", g, w)
	}
}

func TestTypedUnitMatchesFromMap(t *testing.T) {
	template := testTemplate(t)
	current := int64(1)
	maximum := "level"
	typed := must(NewUnit("u", UnitOptions{
		Template:  template,
		Name:      "U",
		Tags:      []string{"b", "a"},
		Stats:     []*engine.Stat{must(engine.NewBaseStat("level", 3))},
		Resources: []*ResourceEntry{must(NewResourceEntry("ki", ResourceEntryOptions{Current: &current, Maximum: &maximum}))},
		Modifiers: []*engine.Modifier{must(engine.NewModifier("m", engine.Named("level"), engine.Add, "1", engine.ModifierOptions{}))},
	}))
	loaded := must(UnitFromMap(typed.ToMap(), template, nil))
	if g, w := conformance.Normalize(t, loaded.ToMap()), conformance.Normalize(t, typed.ToMap()); !reflect.DeepEqual(g, w) {
		t.Errorf("ToMap() = %v, want %v", g, w)
	}
	if g, w := conformance.Normalize(t, must(loaded.Resolve())), conformance.Normalize(t, must(typed.Resolve())); !reflect.DeepEqual(g, w) {
		t.Errorf("Resolve() = %v, want %v", g, w)
	}
	if got := typed.Tags(); !reflect.DeepEqual(got, []string{"a", "b"}) {
		t.Errorf("Tags() = %v", got)
	}
}

func TestTemplateRejectsDuplicateNames(t *testing.T) {
	_, err := NewUnitTemplate(nil, []*ResourceDefinition{
		must(NewResourceDefinition("hp", "1", "0")),
		must(NewResourceDefinition("hp", "2", "0")),
	}, nil)
	wantError(t, err, specerr.InvalidDefinition, "hp")
}

func TestTemplateAccessorsAreSorted(t *testing.T) {
	template := must(UnitTemplateFromMap(map[string]any{
		"stats":  map[string]any{"b": map[string]any{"base": 1}, "a": map[string]any{"base": 2}},
		"checks": map[string]any{"z": map[string]any{"roll": "1"}, "y": map[string]any{"roll": "2", "comparator": "equal"}},
	}))
	stats := template.Stats()
	if len(stats) != 2 || stats[0].Name() != "a" || stats[1].Name() != "b" {
		t.Errorf("Stats() = %v", stats)
	}
	checks := template.Checks()
	if len(checks) != 2 || checks[0].Name() != "y" || checks[0].Comparator() != engine.Equal {
		t.Errorf("Checks() = %v", checks)
	}
	if _, ok := template.Check("missing"); ok {
		t.Error("Check(missing) found")
	}
	if len(template.Resources()) != 0 {
		t.Error("Resources() not empty")
	}
}

func TestUnitResourceWithoutDefinitionNeedsMaximum(t *testing.T) {
	current := int64(1)
	entry := must(NewResourceEntry("ki", ResourceEntryOptions{Current: &current}))
	_, err := NewUnit("u", UnitOptions{Resources: []*ResourceEntry{entry}})
	wantError(t, err, specerr.InvalidDefinition, "ki")
}

func TestResourceEntryRejectsUnsafeCurrent(t *testing.T) {
	current := int64(1) << 60
	_, err := NewResourceEntry("ki", ResourceEntryOptions{Current: &current})
	wantError(t, err, specerr.InvalidDefinition, "ki")
}

func TestDefaultTemplateIsEmpty(t *testing.T) {
	resolution := must(must(NewUnit("u", UnitOptions{})).Resolve())
	got := conformance.Normalize(t, resolution)
	want := map[string]any{"stats": map[string]any{}, "resources": map[string]any{}}
	if !reflect.DeepEqual(got, want) {
		t.Errorf("Resolve() = %v, want %v", got, want)
	}
}

func TestFailedResolutionChangesNothing(t *testing.T) {
	unit := must(UnitFromMap(map[string]any{
		"id":        "u",
		"resources": map[string]any{"hit_points": map[string]any{"current": 5}},
	}, testTemplate(t), nil))
	bad := must(engine.NewModifier("bad", engine.Named("level"), engine.Add, "missing", engine.ModifierOptions{}))
	if err := unit.AddModifier(bad); err != nil {
		t.Fatal(err)
	}
	if _, err := unit.Resolve(); err == nil {
		t.Fatal("Resolve() succeeded")
	}
	got := conformance.Normalize(t, unit.ToMap()["resources"])
	if want := map[string]any{"hit_points": map[string]any{"current": 5.0}}; !reflect.DeepEqual(got, want) {
		t.Errorf("resources = %v, want %v", got, want)
	}
}

func TestFailedOperationKeepsClamping(t *testing.T) {
	unit := must(UnitFromMap(map[string]any{
		"id":        "u",
		"resources": map[string]any{"hit_points": map[string]any{"current": 99}},
	}, testTemplate(t), nil))
	_, err := unit.ChangeResource("hit_points", int64(1)<<60)
	wantError(t, err, specerr.InvalidAmount, "")
	got := conformance.Normalize(t, unit.ToMap()["resources"])
	if want := map[string]any{"hit_points": map[string]any{"current": 18.0}}; !reflect.DeepEqual(got, want) {
		t.Errorf("resources = %v, want %v", got, want)
	}
}

func TestUnknownResourceIsCheckedBeforeResolution(t *testing.T) {
	unit := must(NewUnit("u", UnitOptions{Template: testTemplate(t)}))
	_, err := unit.SetResource("mana", 1)
	wantError(t, err, specerr.UnknownResource, "mana")
}

func TestUnitPipelineHooksApplyToChecks(t *testing.T) {
	unit := must(NewUnit("u", UnitOptions{Template: testTemplate(t)}))
	unit.Pipelines().Check.AddHook(engine.Finalize, func(r *engine.Resolution) error {
		r.Tags["seen"] = struct{}{}
		return nil
	}, -1)
	result := must(unit.Check("save", CheckCallOptions{Source: rng.NewXoshiro128StarStar(1)}))
	if !reflect.DeepEqual(result.Tags, []string{"seen"}) {
		t.Errorf("Tags = %v, want [seen]", result.Tags)
	}
}

func TestCheckVariablesReplaceStats(t *testing.T) {
	unit := must(NewUnit("u", UnitOptions{Template: testTemplate(t)}))
	low := must(unit.Check("save", CheckCallOptions{Source: rng.NewXoshiro128StarStar(1)}))
	high := must(unit.Check("save", CheckCallOptions{
		Source:    rng.NewXoshiro128StarStar(1),
		Variables: map[string]int64{"level": 102},
	}))
	if high.Total-low.Total != 100 {
		t.Errorf("totals = %d, %d; want a difference of 100", low.Total, high.Total)
	}
}

func TestAddModifierRequiresAModifier(t *testing.T) {
	if err := must(NewUnit("u", UnitOptions{})).AddModifier(nil); err == nil {
		t.Error("AddModifier(nil) succeeded")
	}
}

func TestModifiersAreACopy(t *testing.T) {
	m := must(engine.NewModifier("m", engine.Named("x"), engine.Add, "1", engine.ModifierOptions{}))
	unit := must(NewUnit("u", UnitOptions{Modifiers: []*engine.Modifier{m, m}}))
	unit.Modifiers()[0] = nil
	if unit.Modifiers()[0] != m {
		t.Error("Modifiers() is not a copy")
	}
	if !unit.RemoveModifier("m") || len(unit.Modifiers()) != 1 || unit.RemoveModifier("n") {
		t.Error("RemoveModifier removes the first match only")
	}
}

func TestCheckUsesSystemRandomByDefault(t *testing.T) {
	result := must(must(NewUnit("u", UnitOptions{Template: testTemplate(t)})).Check("save", CheckCallOptions{}))
	if result.Total < 3 || result.Total > 22 {
		t.Errorf("Total = %d, want 3..22", result.Total)
	}
}

func TestAccessors(t *testing.T) {
	template := testTemplate(t)
	pipelines := NewPipelines()
	unit := must(NewUnit("u", UnitOptions{Template: template, Name: "U", Pipelines: pipelines}))
	if unit.ID() != "u" || unit.Name() != "U" || unit.Template() != template || unit.Pipelines() != pipelines {
		t.Error("accessors")
	}
	definition, ok := template.Resource("hit_points")
	if !ok || definition.Maximum().Text() != "8 + level * 5" || definition.Minimum().Text() != "0" {
		t.Error("Resource(hit_points)")
	}
}

func combatTemplate(t *testing.T) *UnitTemplate {
	t.Helper()
	return must(UnitTemplateFromMap(map[string]any{
		"stats": map[string]any{"armor_class": map[string]any{"base": 10}},
		"resources": map[string]any{
			"hit_points": map[string]any{"maximum": "20"},
			"shield":     map[string]any{"maximum": "10", "initial": "0"},
		},
		"actions": map[string]any{"hit": map[string]any{
			"check":   map[string]any{"roll": "20", "tags": []any{"attack"}},
			"against": "armor_class",
			"damage":  []any{map[string]any{"type": "fire", "roll": "1d6"}},
		}},
		"damage": map[string]any{"resource": "hit_points", "buffers": []any{"shield"}},
	}))
}

func TestDamageHooksCanDoubleDice(t *testing.T) {
	template := combatTemplate(t)
	actor, target := must(NewUnit("a", UnitOptions{Template: template})), must(NewUnit("t", UnitOptions{Template: template}))
	actor.Pipelines().Damage.AddHook(engine.Modify, func(r *engine.DamageResolution) error {
		for _, part := range r.Parts {
			expr := must(dice.Parse(part.Expression))
			part.Expression = must(expr.ScaleDice(2)).Text()
		}
		return nil
	}, 1)
	result := must(actor.Act("hit", target, ActCallOptions{Source: rng.NewXoshiro128StarStar(42)}))
	if result.Damage == nil || result.Damage.Parts[0].Expression != "2d6" {
		t.Fatalf("damage = %+v, want expression 2d6", result.Damage)
	}
}

func TestIntakeHooksRunOnTheTarget(t *testing.T) {
	template := combatTemplate(t)
	actor := must(NewUnit("a", UnitOptions{Template: template}))
	target := must(NewUnit("t", UnitOptions{Template: template, Tags: []string{"fireproof"}}))
	target.Pipelines().Intake.AddHook(Adjust, func(r *IntakeResolution) error {
		if slices.Contains(r.Unit.Tags(), "fireproof") {
			for i := range r.Instances {
				if r.Instances[i].Type == "fire" {
					r.Instances[i].Adjusted = 0
				}
			}
		}
		r.Tags["immune"] = struct{}{}
		return nil
	}, 1)
	result := must(actor.Act("hit", target, ActCallOptions{Source: rng.NewXoshiro128StarStar(42)}))
	if result.Intake == nil || result.Intake.Total != 0 || !slices.Equal(result.Intake.Tags, []string{"immune"}) || len(result.Intake.Changes) != 0 {
		t.Fatalf("intake = %+v", result.Intake)
	}
	if hp := must(target.Resolve()).Resources["hit_points"].Current; hp != 20 {
		t.Errorf("hit points = %d, want 20", hp)
	}
}

func TestTakeDamage(t *testing.T) {
	unit := must(NewUnit("t", UnitOptions{Template: combatTemplate(t)}))
	if total := must(unit.TakeDamage([]DamageInstance{{Type: "cold", Amount: 3}})).Total; total != 3 {
		t.Errorf("total = %d, want 3", total)
	}
	instances := must(DamageInstancesFromAny([]any{map[string]any{"type": "cold", "amount": 2}}))
	if total := must(unit.TakeDamage(instances)).Total; total != 2 {
		t.Errorf("total = %d, want 2", total)
	}
	if hp := must(unit.Resolve()).Resources["hit_points"].Current; hp != 15 {
		t.Errorf("hit points = %d, want 15", hp)
	}
	_, err := unit.TakeDamage([]DamageInstance{{Type: "cold", Amount: -1}})
	wantError(t, err, specerr.InvalidAmount, "")
}

func TestUnitActionsMergeWithTemplateActions(t *testing.T) {
	unit := must(UnitFromMap(map[string]any{
		"id":      "u",
		"actions": map[string]any{"kick": map[string]any{"check": map[string]any{"roll": "1d20"}}},
	}, combatTemplate(t), nil))
	var names []string
	for _, action := range unit.Actions() {
		names = append(names, action.Name())
	}
	if !slices.Equal(names, []string{"hit", "kick"}) {
		t.Errorf("Actions() = %v, want [hit kick]", names)
	}
	if _, ok := unit.Action("hit"); !ok {
		t.Error("Action(hit) not found")
	}
}

func TestResourceDefinitionInitial(t *testing.T) {
	definition := must(must(NewResourceDefinition("shield", "10", "0")).WithInitial("2"))
	template := must(NewUnitTemplate(nil, []*ResourceDefinition{definition}, nil))
	if current := must(must(NewUnit("u", UnitOptions{Template: template})).Resolve()).Resources["shield"].Current; current != 2 {
		t.Errorf("current = %d, want 2", current)
	}
	_, err := definition.WithInitial("1d4")
	wantError(t, err, specerr.DiceNotAllowed, "shield")
}

func TestTemplateDamageEntryMustNameResources(t *testing.T) {
	_, err := NewUnitTemplateWith(nil, nil, nil, TemplateOptions{Damage: &DamageEntry{Resource: "hit_points"}})
	wantError(t, err, specerr.InvalidDefinition, "damage")
	if _, err := NewUnitTemplateWith(nil, nil, nil, TemplateOptions{Damage: &DamageEntry{Resource: "hit_points"}, Partial: true}); err != nil {
		t.Errorf("partial template: %v", err)
	}
}

func TestTypedConditions(t *testing.T) {
	slow := must(engine.NewModifier("slow", engine.Named("speed"), engine.Add, "-10", engine.ModifierOptions{}))
	prone := must(NewConditionDefinition("prone", ConditionDefinitionOptions{Modifiers: []*engine.Modifier{slow}}))
	asleep := must(NewConditionDefinition("asleep", ConditionDefinitionOptions{
		Includes: []string{"prone"}, Tags: []string{"b", "a", "a"}, BlockedBy: []string{"elf"},
	}))
	speed := must(engine.NewBaseStat("speed", 30))
	template := must(NewUnitTemplateWith([]*engine.Stat{speed}, nil, nil, TemplateOptions{
		Conditions: []*ConditionDefinition{prone, asleep},
	}))
	if got := template.Conditions(); len(got) != 2 || got[0] != asleep {
		t.Fatalf("Conditions() = %v", got)
	}
	if !reflect.DeepEqual(asleep.Tags(), []string{"a", "b"}) {
		t.Errorf("Tags() = %v", asleep.Tags())
	}
	unit := must(NewUnit("u", UnitOptions{Template: template, Conditions: []string{"asleep", "asleep"}}))
	if !reflect.DeepEqual(unit.Conditions(), []string{"asleep"}) {
		t.Errorf("Conditions() = %v", unit.Conditions())
	}
	if !reflect.DeepEqual(unit.ActiveConditions(), []string{"asleep", "prone"}) {
		t.Errorf("ActiveConditions() = %v", unit.ActiveConditions())
	}
	if values := must(unit.Variables()); values["speed"] != 20 {
		t.Errorf("speed = %d, want 20", values["speed"])
	}
	if unit.RemoveCondition("prone") || !unit.RemoveCondition("asleep") {
		t.Error("RemoveCondition")
	}
	elf := must(NewUnit("e", UnitOptions{Template: template, Tags: []string{"elf"}}))
	if added := must(elf.AddCondition("asleep")); added {
		t.Error("blocked condition was added")
	}
	_, err := elf.AddCondition("cursed")
	wantError(t, err, specerr.UnknownCondition, "cursed")
	_, err = NewUnit("x", UnitOptions{Template: template, Conditions: []string{"cursed"}})
	wantError(t, err, specerr.UnknownCondition, "cursed")

	_, err = NewConditionDefinition("Bad", ConditionDefinitionOptions{})
	wantError(t, err, specerr.InvalidDefinition, "Bad")
	loop := must(NewConditionDefinition("loop", ConditionDefinitionOptions{Includes: []string{"loop"}}))
	_, err = NewUnitTemplateWith(nil, nil, nil, TemplateOptions{Conditions: []*ConditionDefinition{loop}})
	wantError(t, err, specerr.CircularDependency, "loop")
	// A partial template (a ruleset document) may include undefined conditions.
	dangling := must(NewConditionDefinition("dangling", ConditionDefinitionOptions{Includes: []string{"elsewhere"}}))
	if _, err := NewUnitTemplateWith(nil, nil, nil, TemplateOptions{Conditions: []*ConditionDefinition{dangling}, Partial: true}); err != nil {
		t.Errorf("partial template: %v", err)
	}
}

func TestSaveActionAccessors(t *testing.T) {
	action := must(ActionDefinitionFromMap("breath", map[string]any{
		"save":       map[string]any{"check": "save", "dc": "12"},
		"conditions": []any{"b", "a"},
	}))
	if action.Check() != nil || action.Save().Check != "save" || action.Save().DC.Text() != "12" {
		t.Errorf("Check() = %v, Save() = %v", action.Check(), action.Save())
	}
	if action.OnSuccess() != OnSuccessNone || !reflect.DeepEqual(action.Conditions(), []string{"a", "b"}) {
		t.Errorf("OnSuccess() = %q, Conditions() = %v", action.OnSuccess(), action.Conditions())
	}
	_, err := ActionDefinitionFromMap("breath", map[string]any{"save": map[string]any{"check": "save", "dc": "1d4"}})
	wantError(t, err, specerr.DiceNotAllowed, "breath")
}

func TestTakeDamageOptions(t *testing.T) {
	template := combatTemplate(t)
	unit := must(NewUnit("u", UnitOptions{Template: template}))
	var seen []string
	unit.Pipelines().Intake.AddHook(Apply, func(r *IntakeResolution) error {
		if r.Rng == nil {
			t.Error("nil Rng")
		}
		seen = r.RequestTags
		return nil
	}, 1)
	if _, err := unit.TakeDamage([]DamageInstance{{Type: "fire", Amount: 1}}); err != nil || len(seen) != 0 {
		t.Errorf("no options: %v, %v", seen, err)
	}
	result, err := unit.TakeDamage([]DamageInstance{{Type: "fire", Amount: 1}}, DamageCallOptions{Tags: []string{"b", "a", "b"}})
	if err != nil || !reflect.DeepEqual(seen, []string{"a", "b"}) || result.Checks == nil {
		t.Errorf("tags: %v, %v, %v", seen, result, err)
	}
	_, err = unit.TakeDamage(nil, DamageCallOptions{Tags: []string{"Bad"}})
	wantError(t, err, specerr.InvalidDefinition, "u")
}
