package srd52_test

import (
	"fmt"

	"github.com/StoneSongInn/stonesong-sdk/go/engine"
	"github.com/StoneSongInn/stonesong-sdk/go/rng"
	"github.com/StoneSongInn/stonesong-sdk/go/rulesets"
	"github.com/StoneSongInn/stonesong-sdk/go/units"
)

func Example() {
	ruleset, _ := rulesets.DefaultRegistry().Compose("srd52")
	goblin, _ := ruleset.Unit("goblin_warrior", "goblin")
	guard, _ := ruleset.Unit("guard", "guard")
	advantage, _ := engine.NewModifier("adv", engine.Tagged("attack_roll"), engine.Tag, "advantage", engine.ModifierOptions{})
	result, _ := goblin.Act("scimitar", guard, units.ActCallOptions{
		Modifiers: []*engine.Modifier{advantage}, Source: rng.NewXoshiro128StarStar(4),
	})
	var expressions []string
	for _, part := range result.Damage.Parts {
		expressions = append(expressions, part.Expression)
	}
	fmt.Println(result.Check.Tags)
	fmt.Printf("%q\n", expressions)
	// Output:
	// [advantage critical_hit]
	// ["(2d6 + ability.dex_mod)" "2d4"]
}
