package units_test

import (
	"fmt"

	"github.com/StoneSongInn/stonesong-sdk/go/rng"
	"github.com/StoneSongInn/stonesong-sdk/go/units"
)

func ExampleUnit_Check() {
	template, _ := units.UnitTemplateFromMap(map[string]any{
		"stats": map[string]any{
			"ability.dex":     map[string]any{"base": 10},
			"ability.dex_mod": map[string]any{"formula": "(ability.dex - 10) / 2"},
		},
		"checks": map[string]any{"initiative": map[string]any{"roll": "1d20 + ability.dex_mod"}},
	})
	scout, _ := units.UnitFromMap(map[string]any{
		"id":    "scout",
		"stats": map[string]any{"ability.dex": map[string]any{"base": 16}},
	}, template, nil)
	result, _ := scout.Check("initiative", units.CheckCallOptions{Source: rng.NewXoshiro128StarStar(42)})
	fmt.Println(result.Total)
	// Output: 18
}

func ExampleUnit_ChangeResource() {
	template, _ := units.UnitTemplateFromMap(map[string]any{
		"stats":     map[string]any{"level": map[string]any{"base": 2}},
		"resources": map[string]any{"hit_points": map[string]any{"maximum": "8 + level * 5"}},
	})
	scout, _ := units.UnitFromMap(map[string]any{"id": "scout"}, template, nil)
	change, _ := scout.ChangeResource("hit_points", -5)
	fmt.Println(change.Before, change.After)
	// Output: 18 13
}
