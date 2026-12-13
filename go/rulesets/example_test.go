package rulesets_test

import (
	"fmt"

	"github.com/StoneSongInn/stonesong-sdk/go/rulesets"
)

func ExampleLoad() {
	ruleset, _ := rulesets.Load(&rulesets.Config{Ruleset: "core"})
	unit, _ := ruleset.CreateUnit(map[string]any{
		"id":    "box",
		"stats": map[string]any{"weight": map[string]any{"base": 3}},
	})
	variables, _ := unit.Variables()
	fmt.Println(ruleset.Components(), variables)
	// Output: [core] map[weight:3]
}

func ExampleRegistry_Compose() {
	registry := rulesets.DefaultRegistry()
	_, _ = registry.Register(map[string]any{
		"id": "heroic", "name": "Heroic", "version": "1.0.0", "license": "MIT", "extends": "core",
		"resources": map[string]any{"luck": map[string]any{"maximum": "3"}},
	}, nil)
	ruleset, _ := registry.Compose("heroic")
	fmt.Println(ruleset.Components(), ruleset.Template().ToMap()["resources"])
	// Output: [core heroic] map[luck:map[maximum:3 minimum:0]]
}
