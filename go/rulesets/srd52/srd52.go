// Package srd52 implements the hooks of the srd52 ruleset (fifth edition,
// SRD 5.2.1), as specified in spec/srd52.md.
//
// The ruleset's data is bundled with the rulesets package; Install adds its
// seven hooks, each after its stage's default, in the order spec/srd52.md
// lists (HookOrder, AutomaticFailureOrder, AutomaticCriticalOrder). The rulesets
// package registers Install for srd52 in its default registry, so a ruleset
// composed from rulesets.DefaultRegistry() already has the hooks.
package srd52

import (
	"github.com/StoneSongInn/stonesong-sdk/go/dice"
	"github.com/StoneSongInn/stonesong-sdk/go/engine"
	"github.com/StoneSongInn/stonesong-sdk/go/units"
)

// Hook orders. Every srd52 hook runs after its stage's default (order 0);
// on the check evaluate stage, NaturalResults (HookOrder) runs before
// AutomaticFailure, then AutomaticCritical.
const (
	// HookOrder is the order of every srd52 hook not listed below.
	HookOrder = 100
	// AutomaticFailureOrder is the order of AutomaticFailure.
	AutomaticFailureOrder = 110
	// AutomaticCriticalOrder is the order of AutomaticCritical.
	AutomaticCriticalOrder = 120
)

func has(tags map[string]struct{}, tag string) bool {
	_, ok := tags[tag]
	return ok
}

func contains(tags []string, tag string) bool {
	for _, t := range tags {
		if t == tag {
			return true
		}
	}
	return false
}

// Advantage is the check modify hook for Advantage and Disadvantage. Both
// cancel, however many sources of each; otherwise the first plain 1d20 of
// the base expression becomes 2d20kh1 or 2d20kl1.
func Advantage(r *engine.Resolution) error {
	advantage, disadvantage := has(r.Tags, "advantage"), has(r.Tags, "disadvantage")
	if advantage && disadvantage {
		delete(r.Tags, "advantage")
		delete(r.Tags, "disadvantage")
		return nil
	}
	var keep string
	switch {
	case advantage:
		keep = "kh1"
	case disadvantage:
		keep = "kl1"
	default:
		return nil
	}
	base, err := dice.Parse(r.BaseExpression)
	if err != nil {
		return err
	}
	for index, node := range base.DiceNodes() {
		if node.Count == 1 && node.Sides == 20 && node.Selector == nil {
			replaced, err := base.ReplaceDice(index, "2d20"+keep)
			if err != nil {
				return err
			}
			r.BaseExpression = replaced.Text()
			return nil
		}
	}
	return nil
}

// NaturalResults is the check evaluate hook for Rolling 20 or 1, for checks
// tagged attack_roll only. The kept die of the first d20 term is the natural
// roll: 20 adds critical_hit and hits; 1 adds automatic_miss and misses.
// Hitting and missing apply only with a target number; the margin is
// unchanged.
func NaturalResults(r *engine.Resolution) error {
	if !contains(r.Request.Tags, "attack_roll") || r.Roll == nil {
		return nil
	}
	for _, term := range r.Roll.Dice {
		if term.Sides != 20 {
			continue
		}
		for _, die := range term.Rolls {
			if !die.Kept {
				continue
			}
			hasTarget := r.Request.TargetNumber != nil
			switch die.Value {
			case 20:
				r.Tags["critical_hit"] = struct{}{}
				if hasTarget {
					success := true
					r.Success = &success
				}
			case 1:
				r.Tags["automatic_miss"] = struct{}{}
				if hasTarget {
					success := false
					r.Success = &success
				}
			}
			return nil
		}
		return nil
	}
	return nil
}

// CriticalDamage is the damage modify hook for Critical Hits: with tag
// critical_hit, every part's combined expression rolls its dice twice.
func CriticalDamage(r *engine.DamageResolution) error {
	if !has(r.Tags, "critical_hit") {
		return nil
	}
	for _, part := range r.Parts {
		expression, err := dice.Parse(part.Expression)
		if err != nil {
			return err
		}
		scaled, err := expression.ScaleDice(2)
		if err != nil {
			return err
		}
		part.Expression = scaled.Text()
	}
	return nil
}

// AutomaticFailure is the check evaluate hook for Saving Throws Affected
// (Paralyzed, Petrified, Stunned, Unconscious): with tag automatic_failure
// and a target number, the check fails.
func AutomaticFailure(r *engine.Resolution) error {
	if has(r.Tags, "automatic_failure") && r.Request.TargetNumber != nil {
		success := false
		r.Success = &success
	}
	return nil
}

// AutomaticCritical is the check evaluate hook for Automatic Critical Hits
// (Paralyzed, Unconscious): a successful check tagged attack_roll with tag
// critical_on_hit gains tag critical_hit, so CriticalDamage doubles the
// damage dice.
func AutomaticCritical(r *engine.Resolution) error {
	if contains(r.Request.Tags, "attack_roll") && r.Success != nil && *r.Success && has(r.Tags, "critical_on_hit") {
		r.Tags["critical_hit"] = struct{}{}
	}
	return nil
}

// DamageDefenses is the intake adjust hook for Immunity, then Resistance
// (halve, rounding down), then Vulnerability (double), from the unit's
// effective tags (immunity.fire, resistance.all, ...).
func DamageDefenses(r *units.IntakeResolution) error {
	tags := map[string]struct{}{}
	for _, tag := range r.Unit.EffectiveTags() {
		tags[tag] = struct{}{}
	}
	for i := range r.Instances {
		instance := &r.Instances[i]
		kind := instance.Type
		if has(tags, "immunity."+kind) {
			instance.Adjusted = 0
			continue
		}
		if has(tags, "resistance."+kind) || has(tags, "resistance.all") {
			instance.Adjusted = floorHalf(instance.Adjusted)
		}
		if has(tags, "vulnerability."+kind) || has(tags, "vulnerability.all") {
			instance.Adjusted *= 2
		}
	}
	return nil
}

// floorHalf halves n, rounding toward negative infinity. Adjusted amounts
// are at least 0 after the default adjust, so this matches truncation there.
func floorHalf(n int64) int64 {
	if n < 0 {
		return -((-n + 1) / 2)
	}
	return n / 2
}

// UndeadFortitude is the intake apply hook for Undead Fortitude (Zombie).
// If the unit has effective tag trait.undead_fortitude, its hit_points went
// from above 0 to 0 in this intake, no radiant instance has an adjusted
// amount above 0, and the request tags do not include critical_hit, the unit
// makes its check check.save.con (through its check pipeline, with the
// intake's Rng) against 5 plus the intake's total, appended to Checks. On a
// success, hit_points is set to 1 (updating its Changes entry) and tag
// undead_fortitude is added.
func UndeadFortitude(r *units.IntakeResolution) error {
	if !contains(r.Unit.EffectiveTags(), "trait.undead_fortitude") {
		return nil
	}
	index := -1
	for i, change := range r.Changes {
		if change.Resource == "hit_points" {
			index = i
			break
		}
	}
	if index < 0 || r.Changes[index].Before <= 0 || r.Changes[index].After != 0 {
		return nil
	}
	for _, instance := range r.Instances {
		if instance.Type == "radiant" && instance.Adjusted > 0 {
			return nil
		}
	}
	if contains(r.RequestTags, "critical_hit") {
		return nil
	}
	target := 5 + r.Total
	check, err := r.Unit.Check("check.save.con", units.CheckCallOptions{TargetNumber: &target, Source: r.Rng})
	if err != nil {
		return err
	}
	r.Checks = append(r.Checks, check)
	if check.Success == nil || !*check.Success {
		return nil
	}
	if _, err := r.Unit.SetResource("hit_points", 1); err != nil {
		return err
	}
	change := &r.Changes[index]
	change.After = 1
	change.Applied = 1 - change.Before
	r.Tags["undead_fortitude"] = struct{}{}
	return nil
}

// Install adds the seven srd52 hooks to pipelines: Advantage, NaturalResults,
// CriticalDamage, DamageDefenses, and UndeadFortitude at HookOrder,
// AutomaticFailure at AutomaticFailureOrder, and AutomaticCritical at
// AutomaticCriticalOrder.
func Install(pipelines *units.Pipelines) {
	pipelines.Check.AddHook(engine.Modify, Advantage, HookOrder)
	pipelines.Check.AddHook(engine.Evaluate, NaturalResults, HookOrder)
	pipelines.Damage.AddHook(engine.Modify, CriticalDamage, HookOrder)
	pipelines.Intake.AddHook(units.Adjust, DamageDefenses, HookOrder)
	pipelines.Check.AddHook(engine.Evaluate, AutomaticFailure, AutomaticFailureOrder)
	pipelines.Check.AddHook(engine.Evaluate, AutomaticCritical, AutomaticCriticalOrder)
	pipelines.Intake.AddHook(units.Apply, UndeadFortitude, HookOrder)
}
