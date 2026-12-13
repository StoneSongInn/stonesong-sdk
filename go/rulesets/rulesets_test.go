package rulesets

import (
	"errors"
	"os"
	"path/filepath"
	"reflect"
	"testing"

	"github.com/ashahide/tabletopsdk/go/engine"
	"github.com/ashahide/tabletopsdk/go/internal/conformance"
	"github.com/ashahide/tabletopsdk/go/rng"
	"github.com/ashahide/tabletopsdk/go/specerr"
	"github.com/ashahide/tabletopsdk/go/units"
)

func doc(id string, fields map[string]any) map[string]any {
	m := map[string]any{"id": id, "name": id, "version": "1", "license": "MIT"}
	for key, value := range fields {
		m[key] = value
	}
	return m
}

func tagger(tag string, log *[]string) Installer {
	return func(p *engine.Pipeline) {
		p.AddHook(engine.Evaluate, func(r *engine.Resolution) error {
			*log = append(*log, tag)
			r.Tags[tag] = struct{}{}
			return nil
		}, 1)
	}
}

func wantError(t *testing.T, err error, code specerr.Code, subject string) {
	t.Helper()
	var specErr *specerr.Error
	if !errors.As(err, &specErr) || specErr.Code != code || specErr.Subject != subject {
		t.Fatalf("error = %v, want (%s, %q)", err, code, subject)
	}
}

func TestInstallersRunInCompositionOrder(t *testing.T) {
	var log []string
	registry := NewRegistry()
	if _, err := registry.Register(doc("over", nil), tagger("over", &log)); err != nil {
		t.Fatal(err)
	}
	base := doc("base", map[string]any{"checks": map[string]any{"c": map[string]any{"roll": "1d20"}}})
	if _, err := registry.Register(base, tagger("base", &log)); err != nil {
		t.Fatal(err)
	}
	ruleset, err := registry.Compose("base", "over")
	if err != nil {
		t.Fatal(err)
	}
	unit, err := ruleset.CreateUnit(map[string]any{"id": "u"})
	if err != nil {
		t.Fatal(err)
	}
	result, err := unit.Check("c", units.CheckCallOptions{Source: rng.NewXoshiro128StarStar(0)})
	if err != nil {
		t.Fatal(err)
	}
	if !reflect.DeepEqual(log, []string{"base", "over"}) || !reflect.DeepEqual(result.Tags, []string{"base", "over"}) {
		t.Errorf("log = %v, tags = %v", log, result.Tags)
	}
}

func TestEachPipelineIsNew(t *testing.T) {
	ruleset, err := DefaultRegistry().Compose("core")
	if err != nil {
		t.Fatal(err)
	}
	ruleset.Pipeline().AddHook(engine.Build, func(*engine.Resolution) error { return nil }, 0)
	if n := len(ruleset.Pipeline().Hooks(engine.Build)); n != 1 {
		t.Errorf("build hooks = %d, want 1", n)
	}
}

func TestRegisterADefinition(t *testing.T) {
	definition, err := NewRulesetDefinition(doc("x", nil), nil)
	if err != nil {
		t.Fatal(err)
	}
	registry := NewRegistry()
	if err := registry.RegisterDefinition(definition); err != nil {
		t.Fatal(err)
	}
	if got, ok := registry.Get("x"); !ok || got != definition {
		t.Error("Get(x)")
	}
	if !reflect.DeepEqual(registry.IDs(), []string{"x"}) {
		t.Errorf("IDs() = %v", registry.IDs())
	}
	wantError(t, registry.RegisterDefinition(definition), specerr.InvalidDefinition, "x")
}

func TestDefinitionRoundTrips(t *testing.T) {
	data := doc("x", map[string]any{"extends": "core", "stats": map[string]any{"a": map[string]any{"base": 1}}})
	definition, err := NewRulesetDefinition(data, nil)
	if err != nil {
		t.Fatal(err)
	}
	want := doc("x", map[string]any{
		"extends": "core", "stats": map[string]any{"a": map[string]any{"base": 1}},
		"resources": map[string]any{}, "checks": map[string]any{},
	})
	if g, w := conformance.Normalize(t, definition.ToMap()), conformance.Normalize(t, want); !reflect.DeepEqual(g, w) {
		t.Errorf("ToMap() = %v, want %v", g, w)
	}
	if extends, ok := definition.Extends(); !ok || extends != "core" {
		t.Error("Extends()")
	}
	if definition.ID() != "x" || definition.Name() != "x" || definition.Version() != "1" || definition.License() != "MIT" {
		t.Error("accessors")
	}
	if definition.Install() != nil || definition.Template() == nil {
		t.Error("Install() or Template()")
	}
}

func TestDefaultRegistryHoldsBundledRulesets(t *testing.T) {
	if ids := DefaultRegistry().IDs(); !reflect.DeepEqual(ids, []string{"core"}) {
		t.Errorf("IDs() = %v, want [core]", ids)
	}
}

func TestDefaultRegistriesAreIndependent(t *testing.T) {
	if _, err := DefaultRegistry().Register(doc("extra", nil), nil); err != nil {
		t.Fatal(err)
	}
	if _, ok := DefaultRegistry().Get("extra"); ok {
		t.Error("registration leaked into a new default registry")
	}
}

func writeConfig(t *testing.T, text string) string {
	t.Helper()
	dir := t.TempDir()
	if err := os.WriteFile(filepath.Join(dir, ConfigFile), []byte(text), 0o600); err != nil {
		t.Fatal(err)
	}
	return dir
}

func env(values map[string]string) func(string) string {
	return func(key string) string { return values[key] }
}

func TestLoadConfigReadsEnvironmentThenFile(t *testing.T) {
	dir := writeConfig(t, `{"ruleset": "basic", "overlays": ["x"]}`)
	for _, tc := range []struct {
		environment map[string]string
		want        Config
	}{
		{map[string]string{EnvironmentVariable: "srd52"}, Config{Ruleset: "srd52", Overlays: []string{}}},
		{map[string]string{}, Config{Ruleset: "basic", Overlays: []string{"x"}}},
		{map[string]string{EnvironmentVariable: ""}, Config{Ruleset: "basic", Overlays: []string{"x"}}},
	} {
		got, err := LoadConfigFrom(nil, env(tc.environment), dir)
		if err != nil {
			t.Fatal(err)
		}
		if !reflect.DeepEqual(got, tc.want) {
			t.Errorf("LoadConfigFrom(%v) = %v, want %v", tc.environment, got, tc.want)
		}
	}
}

func TestLoadConfigDefaultsToCoreWithoutAFile(t *testing.T) {
	got, err := LoadConfigFrom(nil, env(nil), t.TempDir())
	if err != nil {
		t.Fatal(err)
	}
	if !reflect.DeepEqual(got, Config{Ruleset: "core", Overlays: []string{}}) {
		t.Errorf("LoadConfigFrom() = %v", got)
	}
}

func TestLoadConfigReportsAMalformedFile(t *testing.T) {
	_, err := LoadConfigFrom(nil, env(nil), writeConfig(t, `{"ruleset": "core"} trailing`))
	wantError(t, err, specerr.InvalidDefinition, "config")
}

func TestExplicitConfigWins(t *testing.T) {
	explicit, err := NewConfig("core")
	if err != nil {
		t.Fatal(err)
	}
	got, err := LoadConfigFrom(&explicit, env(map[string]string{EnvironmentVariable: "x"}), writeConfig(t, "{"))
	if err != nil {
		t.Fatal(err)
	}
	if got.Ruleset != "core" {
		t.Errorf("LoadConfigFrom() = %v", got)
	}
}

func TestLoadComposesFromTheDefaultRegistry(t *testing.T) {
	ruleset, err := Load(&Config{Ruleset: "core"})
	if err != nil {
		t.Fatal(err)
	}
	if !reflect.DeepEqual(ruleset.Components(), []string{"core"}) {
		t.Errorf("Components() = %v", ruleset.Components())
	}
	_, err = Load(&Config{Ruleset: "missing"})
	wantError(t, err, specerr.UnknownRuleset, "missing")
}

func TestInvalidConfig(t *testing.T) {
	_, err := NewConfig("Core")
	wantError(t, err, specerr.InvalidDefinition, "config")
	_, err = NewConfig("core", "ok", "Bad")
	wantError(t, err, specerr.InvalidDefinition, "config")
	_, err = ResolveConfig(&Config{Ruleset: "my.rules"}, "", nil)
	wantError(t, err, specerr.InvalidDefinition, "config")
}

func TestConfigToMap(t *testing.T) {
	config, err := ConfigFromMap(map[string]any{"ruleset": "core", "overlays": []any{"a", "b"}})
	if err != nil {
		t.Fatal(err)
	}
	want := map[string]any{"ruleset": "core", "overlays": []string{"a", "b"}}
	if got := config.ToMap(); !reflect.DeepEqual(got, want) {
		t.Errorf("ToMap() = %v, want %v", got, want)
	}
}
