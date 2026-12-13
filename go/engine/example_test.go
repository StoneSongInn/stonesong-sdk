package engine_test

import (
	"fmt"

	"github.com/StoneSongInn/stonesong-sdk/go/engine"
	"github.com/StoneSongInn/stonesong-sdk/go/rng"
)

func ExampleResolveCheck() {
	bless, _ := engine.NewModifier("bless", engine.Tagged("attack"), engine.Add, "1d4", engine.ModifierOptions{})
	target := int64(15)
	request, _ := engine.NewCheckRequest("attack", "1d20 + 3", engine.CheckOptions{
		Tags:         []string{"attack"},
		TargetNumber: &target,
		Modifiers:    []*engine.Modifier{bless},
	})
	result, _ := engine.ResolveCheck(request, rng.NewXoshiro128StarStar(42))
	fmt.Println(result.Expression, result.Total, *result.Success)
	// Output: (1d20 + 3) + (1d4) 19 true
}

func ExampleStatBlock_Resolve() {
	block, _ := engine.StatBlockFromMap(map[string]any{"stats": map[string]any{
		"strength":     map[string]any{"base": 15},
		"strength_mod": map[string]any{"formula": "(strength - 10) / 2"},
	}})
	belt, _ := engine.NewModifier("belt", engine.Named("strength"), engine.Set, "21", engine.ModifierOptions{})
	outcomes, _ := block.Resolve([]*engine.Modifier{belt})
	fmt.Println(outcomes["strength_mod"].Value)
	// Output: 5
}
