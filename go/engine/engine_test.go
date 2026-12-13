package engine

import (
	"encoding/json"
	"errors"
	"fmt"
	"reflect"
	"slices"
	"strings"
	"testing"

	"github.com/StoneSongInn/stonesong-sdk/go/dice"
	"github.com/StoneSongInn/stonesong-sdk/go/rng"
	"github.com/StoneSongInn/stonesong-sdk/go/specerr"
)

func mustRequest(t *testing.T, name, roll string, opts CheckOptions) *CheckRequest {
	t.Helper()
	request, err := NewCheckRequest(name, roll, opts)
	if err != nil {
		t.Fatal(err)
	}
	return request
}

func mustModifier(t *testing.T, id, target string, op Operation, value string, opts ModifierOptions) *Modifier {
	t.Helper()
	modifier, err := NewModifier(id, ParseTarget(target), op, value, opts)
	if err != nil {
		t.Fatal(err)
	}
	return modifier
}

func specError(t *testing.T, err error) *specerr.Error {
	t.Helper()
	var specErr *specerr.Error
	if !errors.As(err, &specErr) {
		t.Fatalf("error = %v, want a *specerr.Error", err)
	}
	return specErr
}

func TestHooksRunInOrderAroundDefaults(t *testing.T) {
	var calls []string
	pipeline := NewPipeline()
	pipeline.AddHook(Roll, func(r *Resolution) error {
		calls = append(calls, fmt.Sprintf("after:%t", r.Roll != nil))
		return nil
	}, 1)
	pipeline.AddHook(Roll, func(r *Resolution) error {
		calls = append(calls, fmt.Sprintf("before:%t", r.Roll != nil))
		return nil
	}, -1)
	pipeline.AddHook(Roll, func(*Resolution) error {
		calls = append(calls, "after-second")
		return nil
	}, 1)
	if _, err := pipeline.Resolve(mustRequest(t, "c", "1d20", CheckOptions{}), rng.NewXoshiro128StarStar(0)); err != nil {
		t.Fatal(err)
	}
	if want := []string{"before:false", "after:true", "after-second"}; !slices.Equal(calls, want) {
		t.Errorf("calls = %v, want %v", calls, want)
	}
}

func TestStagesRunInOrder(t *testing.T) {
	var seen []string
	pipeline := NewPipeline()
	for i := len(Stages) - 1; i >= 0; i-- {
		stage := Stages[i]
		pipeline.AddHook(stage, func(*Resolution) error {
			seen = append(seen, string(stage))
			return nil
		}, 0)
	}
	if _, err := pipeline.Resolve(mustRequest(t, "c", "1", CheckOptions{}), rng.NewXoshiro128StarStar(0)); err != nil {
		t.Fatal(err)
	}
	if want := []string{"build", "modify", "roll", "evaluate", "finalize"}; !slices.Equal(seen, want) {
		t.Errorf("stages = %v, want %v", seen, want)
	}
}

func TestBuildHookCanAddModifiers(t *testing.T) {
	aid := mustModifier(t, "aid", "c", Add, "2", ModifierOptions{})
	pipeline := NewPipeline()
	pipeline.AddHook(Build, func(r *Resolution) error {
		r.Request.Modifiers = append(r.Request.Modifiers, aid)
		return nil
	}, 0)
	result, err := pipeline.Resolve(mustRequest(t, "c", "10", CheckOptions{}), rng.NewXoshiro128StarStar(0))
	if err != nil {
		t.Fatal(err)
	}
	if result.Total != 12 || !slices.Equal(result.Applied, []string{"aid"}) {
		t.Errorf("total, applied = %d, %v; want 12, [aid]", result.Total, result.Applied)
	}
}

func TestModifyHookCanReplaceTheRoll(t *testing.T) {
	pipeline := NewPipeline()
	pipeline.AddHook(Modify, func(r *Resolution) error {
		r.BaseExpression = "2d20kh1"
		return nil
	}, 1)
	result, err := pipeline.Resolve(mustRequest(t, "c", "1d20", CheckOptions{}), rng.NewXoshiro128StarStar(3))
	if err != nil {
		t.Fatal(err)
	}
	// 2d20 with seed 3 rolls 1 and 18.
	if result.Expression != "(2d20kh1)" || result.Total != 18 {
		t.Errorf("expression, total = %q, %d; want (2d20kh1), 18", result.Expression, result.Total)
	}
}

func TestEvaluateHookCanTagAndChangeSuccess(t *testing.T) {
	pipeline := NewPipeline()
	pipeline.AddHook(Evaluate, func(r *Resolution) error {
		if r.Roll.Dice[0].Rolls[0].Value == 1 {
			r.Tags["fumble"] = struct{}{}
			failed := false
			r.Success = &failed
		}
		return nil
	}, 1)
	target := int64(10)
	request := mustRequest(t, "c", "2d20kl1 + 100", CheckOptions{TargetNumber: &target})
	result, err := pipeline.Resolve(request, rng.NewXoshiro128StarStar(3))
	if err != nil {
		t.Fatal(err)
	}
	if !slices.Equal(result.Tags, []string{"fumble"}) || result.Success == nil || *result.Success || result.Total != 101 {
		t.Errorf("tags, success, total = %v, %v, %d; want [fumble], false, 101", result.Tags, result.Success, result.Total)
	}
}

func TestHookErrorsPropagate(t *testing.T) {
	failure := errors.New("hook failed")
	ran := false
	pipeline := NewPipeline()
	pipeline.AddHook(Finalize, func(*Resolution) error { return failure }, -1)
	pipeline.AddHook(Finalize, func(*Resolution) error { ran = true; return nil }, 1)
	result, err := pipeline.Resolve(mustRequest(t, "c", "1", CheckOptions{}), nil)
	if !errors.Is(err, failure) || result != nil {
		t.Fatalf("result, error = %v, %v; want nil, %v", result, err, failure)
	}
	if ran {
		t.Error("a hook ran after a failing hook")
	}
}

func TestPipelinesAreIndependent(t *testing.T) {
	first := NewPipeline()
	first.AddHook(Finalize, func(*Resolution) error { return nil }, 0)
	if got := len(first.Hooks(Finalize)); got != 2 {
		t.Errorf("first pipeline has %d finalize hooks, want 2", got)
	}
	if got := len(NewPipeline().Hooks(Finalize)); got != 1 {
		t.Errorf("new pipeline has %d finalize hooks, want 1", got)
	}
}

func TestResolveCheckDefaultsToSystemRandom(t *testing.T) {
	result, err := ResolveCheck(mustRequest(t, "c", "1d20", CheckOptions{}), nil)
	if err != nil {
		t.Fatal(err)
	}
	if result.Total < 1 || result.Total > 20 {
		t.Errorf("total %d out of range", result.Total)
	}
}

func TestCheckResultEncodesEmptyLists(t *testing.T) {
	result, err := ResolveCheck(mustRequest(t, "c", "1", CheckOptions{}), rng.NewXoshiro128StarStar(0))
	if err != nil {
		t.Fatal(err)
	}
	data, err := json.Marshal(result)
	if err != nil {
		t.Fatal(err)
	}
	for _, field := range []string{`"applied":[]`, `"suppressed":[]`, `"tags":[]`, `"target_number":null`, `"success":null`} {
		if !strings.Contains(string(data), field) {
			t.Errorf("%s missing from %s", field, data)
		}
	}
}

func TestTypedConstructorsMatchFromMap(t *testing.T) {
	typed := mustModifier(t, "m", "#t", Add, "2", ModifierOptions{Source: "s", Priority: 1, Group: "g"})
	loaded, err := ModifierFromMap(map[string]any{
		"id": "m", "target": "#t", "operation": "add", "value": "2",
		"source": "s", "priority": json.Number("1"), "group": "g",
	})
	if err != nil {
		t.Fatal(err)
	}
	if typed.ID != loaded.ID || typed.Target != loaded.Target || typed.Operation != loaded.Operation ||
		typed.Value.Text() != loaded.Value.Text() || typed.Source != loaded.Source ||
		typed.Priority != loaded.Priority || typed.Group != loaded.Group {
		t.Errorf("typed %+v != loaded %+v", typed, loaded)
	}

	target := int64(12)
	typedRequest := mustRequest(t, "attack", "1d20 + bonus", CheckOptions{
		Tags: []string{"melee"}, TargetNumber: &target, Comparator: GreaterThan,
		Modifiers: []*Modifier{typed}, Variables: map[string]int64{"bonus": 3},
	})
	loadedRequest, err := CheckRequestFromMap(map[string]any{
		"name": "attack", "roll": "1d20 + bonus", "tags": []any{"melee"},
		"target_number": json.Number("12"), "comparator": "greater_than",
		"modifiers": []any{map[string]any{"id": "m", "target": "#t", "operation": "add", "value": "2",
			"source": "s", "priority": json.Number("1"), "group": "g"}},
		"variables": map[string]any{"bonus": json.Number("3")},
	})
	if err != nil {
		t.Fatal(err)
	}
	a, _ := ResolveCheck(typedRequest, rng.NewXoshiro128StarStar(7))
	b, _ := ResolveCheck(loadedRequest, rng.NewXoshiro128StarStar(7))
	if !reflect.DeepEqual(a, b) {
		t.Errorf("typed result %+v != loaded result %+v", a, b)
	}

	strength, _ := NewBaseStat("strength", 15)
	modifier, _ := NewFormulaStat("strength_mod", "(strength - 10) / 2", "ability_mod")
	typedBlock, err := NewStatBlock([]*Stat{modifier, strength})
	if err != nil {
		t.Fatal(err)
	}
	loadedBlock, err := StatBlockFromMap(map[string]any{"stats": map[string]any{
		"strength":     map[string]any{"base": json.Number("15")},
		"strength_mod": map[string]any{"formula": "(strength - 10) / 2", "tags": []any{"ability_mod"}},
	}})
	if err != nil {
		t.Fatal(err)
	}
	x, _ := typedBlock.Resolve(nil)
	y, _ := loadedBlock.Resolve(nil)
	if !reflect.DeepEqual(x, y) || x["strength_mod"].Value != 2 {
		t.Errorf("typed %v != loaded %v", x, y)
	}

	typedResource, _ := NewResource(0, 10, 10)
	loadedResource, err := ResourceFromMap(map[string]any{"maximum": json.Number("10")})
	if err != nil || *typedResource != *loadedResource {
		t.Errorf("typed %+v != loaded %+v (%v)", typedResource, loadedResource, err)
	}
}

func TestFromMapRejectsNonIntegers(t *testing.T) {
	for _, value := range []any{json.Number("1.5"), 1.5, true, "1", json.Number("9007199254740992"), float64(1 << 60)} {
		_, err := ModifierFromMap(map[string]any{"id": "m", "target": "x", "operation": "add", "value": "1", "priority": value})
		if e := specError(t, err); e.Code != specerr.InvalidModifier || e.Subject != "m" {
			t.Errorf("priority %v: error = %v, want invalid_modifier in m", value, err)
		}
	}
	for _, value := range []any{json.Number("3"), 3, int64(3), 3.0} {
		modifier, err := ModifierFromMap(map[string]any{"id": "m", "target": "x", "operation": "add", "value": "1", "priority": value})
		if err != nil || modifier.Priority != 3 {
			t.Errorf("priority %v (%T): %v, %v", value, value, modifier, err)
		}
	}
}

func TestStatBlockRejectsDuplicateNames(t *testing.T) {
	a1, _ := NewBaseStat("a", 1)
	a2, _ := NewBaseStat("a", 2)
	_, err := NewStatBlock([]*Stat{a1, a2})
	if e := specError(t, err); e.Code != specerr.InvalidDefinition || e.Subject != "a" {
		t.Errorf("error = %v, want invalid_definition in a", err)
	}
}

func TestFailedResourceOperationsChangeNothing(t *testing.T) {
	hp, err := NewResource(0, 10, 10)
	if err != nil {
		t.Fatal(err)
	}
	if _, err := hp.Change(rng.MaxSafeInteger + 1); specError(t, err).Code != specerr.InvalidAmount {
		t.Errorf("error = %v, want invalid_amount", err)
	}
	if hp.Current() != 10 {
		t.Errorf("current = %d after failed change, want 10", hp.Current())
	}
	wide, _ := NewResource(-(1 << 52), 1<<52-1, -(1 << 52))
	if _, err := wide.Set(rng.MaxSafeInteger); specError(t, err).Code != specerr.Overflow {
		t.Errorf("error = %v, want overflow", err)
	}
	if wide.Current() != -(1 << 52) {
		t.Errorf("current = %d after failed set", wide.Current())
	}
}

func TestResourceReportsState(t *testing.T) {
	hp, _ := NewResource(-2, 10, 4)
	change, err := hp.Change(-10)
	if err != nil {
		t.Fatal(err)
	}
	want := ResourceChange{Before: 4, After: -2, Requested: -10, Applied: -6}
	if change != want || hp.Minimum() != -2 || hp.Maximum() != 10 || hp.Current() != -2 {
		t.Errorf("change = %+v, resource = %+v", change, hp)
	}
}

func TestErrorMessageNamesSubject(t *testing.T) {
	_, err := NewCheckRequest("c", "1d20 +", CheckOptions{})
	if got, want := err.Error(), "unexpected end in c at position 6"; got != want {
		t.Errorf("message = %q, want %q", got, want)
	}
}

func TestWithSubjectCopies(t *testing.T) {
	original := specerr.New(specerr.Overflow, 3)
	got := specerr.WithSubject(original, "x")
	if original.Subject != "" || specError(t, got).Subject != "x" {
		t.Errorf("original = %+v, got = %+v", original, got)
	}
	if again := specerr.WithSubject(got, "y"); again != got {
		t.Error("WithSubject replaced an existing subject")
	}
	other := errors.New("other")
	if specerr.WithSubject(other, "x") != other {
		t.Error("WithSubject changed a non-spec error")
	}
}

func TestMultiplyOverflowDoesNotWrap(t *testing.T) {
	m := mustModifier(t, "m", "x", Multiply, "4194304", ModifierOptions{}) // 2^22
	// 2^42 * 2^22 = 2^64 wraps to 0 in int64 arithmetic.
	_, err := ApplyModifiers(Target{Name: "x"}, 1<<42, []*Modifier{m}, nil)
	if e := specError(t, err); e.Code != specerr.Overflow || e.Subject != "m" {
		t.Errorf("error = %v, want overflow in m", err)
	}
}

func TestDiceNodesInEvaluationOrder(t *testing.T) {
	expr, _ := dice.Parse("max(1, 2d6) + -1d4 * 3d8")
	var positions []int
	for _, node := range expr.DiceNodes() {
		positions = append(positions, node.Pos)
	}
	if want := []int{7, 15, 21}; !slices.Equal(positions, want) {
		t.Errorf("positions = %v, want %v", positions, want)
	}
}

func TestHooksAccessor(t *testing.T) {
	p := NewPipeline()
	p.AddHook(Finalize, func(*Resolution) error { return nil }, 1)
	if got := len(p.Hooks(Finalize)); got != 2 {
		t.Errorf("len(Hooks(Finalize)) = %d, want 2", got)
	}
	if got := len(NewPipeline().Hooks(Finalize)); got != 1 {
		t.Errorf("new pipeline has %d finalize hooks, want 1", got)
	}
}

func TestModifierTargets(t *testing.T) {
	tagged := mustModifier(t, "m", "#attack", Add, "1", ModifierOptions{})
	if tagged.Target != Tagged("attack") || tagged.Target.String() != "#attack" {
		t.Errorf("target = %#v (%s), want Tagged(attack)", tagged.Target, tagged.Target)
	}
	if !tagged.Matches(Target{Name: "hit", Tags: []string{"attack"}}) || tagged.Matches(Target{Name: "attack"}) {
		t.Error("tagged target matched wrongly")
	}
	named, err := NewModifier("m", Named("attack"), Add, "1", ModifierOptions{})
	if err != nil {
		t.Fatal(err)
	}
	if named.Target != ParseTarget("attack") || !named.Matches(Target{Name: "attack"}) {
		t.Errorf("named target = %#v", named.Target)
	}
	text, _ := json.Marshal(struct{ T ModifierTarget }{Tagged("attack")})
	if string(text) != `{"T":"#attack"}` {
		t.Errorf("json = %s", text)
	}
	var decoded struct{ T ModifierTarget }
	if err := json.Unmarshal(text, &decoded); err != nil || decoded.T != Tagged("attack") {
		t.Errorf("decoded = %#v, %v", decoded, err)
	}
}

func TestInvalidModifierTarget(t *testing.T) {
	for _, target := range []ModifierTarget{Tagged("Bad"), Named(""), ParseTarget("#"), {Kind: "other", Value: "x"}} {
		_, err := NewModifier("m", target, Add, "1", ModifierOptions{})
		if e := specError(t, err); e.Code != specerr.InvalidModifier || e.Subject != "m" {
			t.Errorf("%#v: error = %v, want invalid_modifier in m", target, err)
		}
	}
}

func TestStatToMap(t *testing.T) {
	base, err := NewBaseStat("level", 2, "b", "a", "b")
	if err != nil {
		t.Fatal(err)
	}
	if got, want := base.ToMap(), map[string]any{"base": int64(2), "tags": []string{"a", "b"}}; !reflect.DeepEqual(got, want) {
		t.Errorf("ToMap() = %v, want %v", got, want)
	}
	formula, err := NewFormulaStat("mod", "level / 2")
	if err != nil {
		t.Fatal(err)
	}
	if got, want := formula.ToMap(), map[string]any{"formula": "level / 2"}; !reflect.DeepEqual(got, want) {
		t.Errorf("ToMap() = %v, want %v", got, want)
	}
}

func TestModifierToMapRoundTrips(t *testing.T) {
	for _, opts := range []ModifierOptions{{}, {Source: "spell", Priority: 3, Group: "luck"}} {
		modifier := mustModifier(t, "m", "#attack", Add, "1d4", opts)
		data := modifier.ToMap()
		if len(data) != 7 {
			t.Errorf("ToMap() = %v, want seven fields", data)
		}
		loaded, err := ModifierFromMap(data)
		if err != nil {
			t.Fatal(err)
		}
		if !reflect.DeepEqual(loaded.ToMap(), data) {
			t.Errorf("round trip = %v, want %v", loaded.ToMap(), data)
		}
	}
	if group := mustModifier(t, "m", "x", Add, "1", ModifierOptions{}).ToMap()["group"]; group != nil {
		t.Errorf("group = %v, want nil", group)
	}
}

func TestExportedHelpers(t *testing.T) {
	if !IsName("ability.dex") || IsName("Bad") {
		t.Error("IsName")
	}
	if n, ok := SafeInt(json.Number("7")); !ok || n != 7 {
		t.Error("SafeInt(7)")
	}
	if _, ok := SafeInt(1.5); ok {
		t.Error("SafeInt(1.5)")
	}
	if !AtMost.Valid() || Comparator("beats").Valid() {
		t.Error("Comparator.Valid")
	}
	expr, _ := dice.Parse("level * 2")
	if n, err := EvaluateDiceFree(expr, map[string]int64{"level": 3}, "x"); err != nil || n != 6 {
		t.Errorf("EvaluateDiceFree = %d, %v", n, err)
	}
	rolled, _ := dice.Parse("1d6")
	if err := specError(t, func() error { _, err := EvaluateDiceFree(rolled, nil, "x"); return err }()); err.Code != specerr.DiceNotAllowed || err.Subject != "x" {
		t.Errorf("EvaluateDiceFree(1d6) = %v", err)
	}
}

func TestTagModifiersKeepTheirText(t *testing.T) {
	m, err := NewModifier("adv", Tagged("attack"), Tag, "advantage", ModifierOptions{})
	if err != nil {
		t.Fatal(err)
	}
	if m.Value != nil || m.Text != "advantage" || m.ToMap()["value"] != "advantage" {
		t.Errorf("modifier = %+v", m)
	}
	again, err := ModifierFromMap(m.ToMap())
	if err != nil || !reflect.DeepEqual(again, m) {
		t.Errorf("round trip = %+v, %v", again, err)
	}
	if _, err := NewModifier("adv", Tagged("attack"), Tag, "d6dl", ModifierOptions{}); err != nil {
		t.Errorf("a name that is not an expression: %v", err)
	}
}

func TestDamagePipelineHooks(t *testing.T) {
	request, err := NewDamageRequest("scimitar", []DamagePart{{Type: "slashing", Roll: "1d6 + 2"}}, DamageOptions{Tags: []string{"critical_hit"}})
	if err != nil {
		t.Fatal(err)
	}
	p := NewDamagePipeline()
	p.AddHook(Modify, func(r *DamageResolution) error {
		if _, critical := r.Tags["critical_hit"]; critical {
			for _, part := range r.Parts {
				expr, err := dice.Parse(part.Expression)
				if err != nil {
					return err
				}
				scaled, err := expr.ScaleDice(2)
				if err != nil {
					return err
				}
				part.Expression = scaled.Text()
			}
		}
		return nil
	}, 1)
	if n := len(p.Hooks(Modify)); n != 2 {
		t.Errorf("modify hooks = %d, want 2", n)
	}
	result, err := p.Resolve(request, rng.NewXoshiro128StarStar(42))
	if err != nil {
		t.Fatal(err)
	}
	if result.Parts[0].Expression != "(2d6 + 2)" || !reflect.DeepEqual(result.Tags, []string{"critical_hit"}) {
		t.Errorf("result = %+v", result)
	}
	stop := errors.New("stop")
	p.AddHook(Roll, func(*DamageResolution) error { return stop }, -1)
	if _, err := p.Resolve(request, nil); !errors.Is(err, stop) {
		t.Errorf("error = %v, want the hook's error", err)
	}
	if n := len(NewDamagePipeline().Hooks(Modify)); n != 1 {
		t.Errorf("new pipeline has %d modify hooks, want 1", n)
	}
}

func TestResolveDamageDefaultsToSystemRandom(t *testing.T) {
	request, err := NewDamageRequest("d", []DamagePart{{Type: "fire", Roll: "1d4"}}, DamageOptions{})
	if err != nil {
		t.Fatal(err)
	}
	result, err := ResolveDamage(request, nil)
	if err != nil || result.Total < 1 || result.Total > 4 {
		t.Errorf("result = %+v, %v", result, err)
	}
}
