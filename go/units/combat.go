package units

import (
	"github.com/StoneSongInn/stonesong-sdk/go/engine"
	"github.com/StoneSongInn/stonesong-sdk/go/rng"
	"github.com/StoneSongInn/stonesong-sdk/go/specerr"
)

// ActionResult is the outcome of an action. Its JSON encoding is the action
// result defined in spec/units.md; Damage and Intake are nil (null) when no
// damage was dealt.
type ActionResult struct {
	// Check is the actor's check, or the target's save for a save action.
	Check *engine.CheckResult `json:"check"`
	// Damage is the damage dealt, or nil.
	Damage *engine.DamageResult `json:"damage"`
	// Intake is the target's intake result, or nil.
	Intake *IntakeResult `json:"intake"`
	// Conditions lists the conditions added to the target, in name order
	// (those already present or blocked are not listed); never nil.
	Conditions []string `json:"conditions"`
}

// ActCallOptions are the optional arguments of Unit.Act.
type ActCallOptions struct {
	// Modifiers apply after the actor's effective modifiers (and, for a check,
	// the target's incoming modifiers) to the check and the damage; for a
	// save action they apply to the target's save.
	Modifiers []*engine.Modifier
	// Variables replace the actor's resolved stats of the same name.
	Variables map[string]int64
	// Source is the random source for the check, the damage, and the
	// target's intake; nil means a new rng.SystemRandom.
	Source rng.RandomSource
}

// Act performs the action called name against target, as "Actions" in
// spec/units.md defines:
//
//  1. An unknown name is specerr.UnknownAction.
//  2. The actor and then the target are resolved; an action condition the
//     target's template does not define is specerr.UnknownCondition.
//  3. For an action with a check, the actor makes it through its check
//     pipeline with the definition's tags plus "vs.<tag>" for each of the
//     target's effective tags, its effective modifiers, then the target's
//     incoming modifiers, then opts.Modifiers, against the target's value
//     of the against stat (specerr.UnknownVariable, subject the action, if
//     it has none). For a save action, the target makes its check named by
//     the save (specerr.UnknownCheck if it has none) through its check
//     pipeline, against the dc evaluated with the actor's stats, with
//     "vs.<tag>" for each of the actor's effective tags, its effective
//     modifiers, then opts.Modifiers.
//  4. If the action lands (a check that does not fail, or a save that
//     fails), or a save succeeded with on_success "half", the damage parts
//     whose when tag (if any) the check result has are rolled through the
//     actor's damage pipeline with the same source,
//  5. and taken by the target through its intake pipeline with the damage
//     result's tags and the same source, each amount halved (rounding down)
//     after a successful save.
//  6. If the action landed, its conditions are added to the target in name
//     order, as AddCondition does.
func (u *Unit) Act(name string, target *Unit, opts ActCallOptions) (*ActionResult, error) {
	action, ok := u.Action(name)
	if !ok {
		return nil, &specerr.Error{Code: specerr.UnknownAction, Position: specerr.NoPosition, Subject: name}
	}
	source := opts.Source
	if source == nil {
		source = rng.NewSystemRandom()
	}
	variables, err := u.Variables()
	if err != nil {
		return nil, err
	}
	targetValues, err := target.Variables()
	if err != nil {
		return nil, err
	}
	for _, condition := range action.conditions {
		if _, defined := target.template.conditions[condition]; !defined {
			return nil, unknownCondition(condition)
		}
	}
	for key, value := range opts.Variables {
		variables[key] = value
	}

	var check *engine.CheckResult
	var lands, halve bool
	if action.save != nil {
		dc, err := engine.EvaluateDiceFree(action.save.DC, variables, name)
		if err != nil {
			return nil, err
		}
		definition, ok := target.template.checks[action.save.Check]
		if !ok {
			return nil, &specerr.Error{Code: specerr.UnknownCheck, Position: specerr.NoPosition, Subject: action.save.Check}
		}
		tags := definition.Tags()
		for _, tag := range u.EffectiveTags() {
			tags = append(tags, "vs."+tag)
		}
		request, err := engine.NewCheckRequest(definition.name, definition.roll.Text(), engine.CheckOptions{
			Tags:         tags,
			TargetNumber: &dc,
			Comparator:   definition.comparator,
			Modifiers:    append(target.effectiveModifiers(), opts.Modifiers...),
			Variables:    targetValues,
		})
		if err != nil {
			return nil, err
		}
		if check, err = target.pipelines.Check.Resolve(request, source); err != nil {
			return nil, err
		}
		succeeded := check.Success != nil && *check.Success
		lands = check.Success != nil && !*check.Success
		halve = succeeded && action.onSuccess == OnSuccessHalf
	} else {
		var targetNumber *int64
		if action.against != "" {
			value, ok := targetValues[action.against]
			if !ok {
				return nil, &specerr.Error{Code: specerr.UnknownVariable, Position: specerr.NoPosition, Subject: name}
			}
			targetNumber = &value
		}
		definition := action.check
		tags := definition.Tags()
		for _, tag := range target.EffectiveTags() {
			tags = append(tags, "vs."+tag)
		}
		modifiers := append(append(u.effectiveModifiers(), target.incomingModifiers()...), opts.Modifiers...)
		request, err := engine.NewCheckRequest(name, definition.roll.Text(), engine.CheckOptions{
			Tags:         tags,
			TargetNumber: targetNumber,
			Comparator:   definition.comparator,
			Modifiers:    modifiers,
			Variables:    variables,
		})
		if err != nil {
			return nil, err
		}
		if check, err = u.pipelines.Check.Resolve(request, source); err != nil {
			return nil, err
		}
		lands = check.Success == nil || *check.Success
	}

	result := &ActionResult{Check: check, Conditions: []string{}}
	checkTags := make(map[string]bool, len(check.Tags))
	for _, tag := range check.Tags {
		checkTags[tag] = true
	}
	var parts []engine.DamagePart
	for _, part := range action.damage {
		if part.When == "" || checkTags[part.When] {
			parts = append(parts, engine.DamagePart{Type: part.Type, Roll: part.Roll.Text(), Tags: part.Tags})
		}
	}
	if len(parts) > 0 && (lands || halve) {
		damageRequest, err := engine.NewDamageRequest(name, parts, engine.DamageOptions{
			Tags:      check.Tags,
			Modifiers: append(u.effectiveModifiers(), opts.Modifiers...),
			Variables: variables,
		})
		if err != nil {
			return nil, err
		}
		damage, err := u.pipelines.Damage.Resolve(damageRequest, source)
		if err != nil {
			return nil, err
		}
		instances := make([]DamageInstance, len(damage.Parts))
		for i, part := range damage.Parts {
			amount := part.Amount
			if halve {
				amount = floorHalf(amount)
			}
			instances[i] = DamageInstance{Type: part.Type, Amount: amount}
		}
		intake, err := target.TakeDamage(instances, DamageCallOptions{Tags: damage.Tags, Source: source})
		if err != nil {
			return nil, err
		}
		result.Damage, result.Intake = damage, intake
	}
	if lands {
		for _, condition := range action.conditions {
			added, err := target.AddCondition(condition)
			if err != nil {
				return nil, err
			}
			if added {
				result.Conditions = append(result.Conditions, condition)
			}
		}
	}
	return result, nil
}

// floorHalf halves n, rounding toward negative infinity.
func floorHalf(n int64) int64 {
	if n < 0 {
		return -((-n + 1) / 2)
	}
	return n / 2
}

// DamageCallOptions are the optional arguments of Unit.TakeDamage.
type DamageCallOptions struct {
	// Tags describe the damage, such as "critical_hit"; names.
	Tags []string
	// Source is the random source for rolls hooks make; nil means a new
	// rng.SystemRandom.
	Source rng.RandomSource
}

// TakeDamage applies damage to the unit through its intake pipeline, as
// "Taking damage" in spec/units.md defines. opts is optional (at most the
// first is used). A unit whose template has no damage entry is
// specerr.InvalidDefinition (subject: the unit's id), checked first; tags
// that are not names are specerr.InvalidDefinition (subject: the unit's
// id), checked next; an instance whose type is not a damage type or whose
// amount is negative or outside the safe range is specerr.InvalidAmount (no
// subject). The unit is then resolved, and errors from resolution and hooks
// are returned as they are.
func (u *Unit) TakeDamage(instances []DamageInstance, opts ...DamageCallOptions) (*IntakeResult, error) {
	if u.template.damage == nil {
		return nil, invalid(u.id)
	}
	var options DamageCallOptions
	if len(opts) > 0 {
		options = opts[0]
	}
	tags, ok := tagSet(append([]string{}, options.Tags...))
	if !ok {
		return nil, invalid(u.id)
	}
	for _, instance := range instances {
		if !engine.IsDamageType(instance.Type) || instance.Amount < 0 || instance.Amount > rng.MaxSafeInteger {
			return nil, specerr.New(specerr.InvalidAmount, specerr.NoPosition)
		}
	}
	source := options.Source
	if source == nil {
		source = rng.NewSystemRandom()
	}
	resolution, err := u.Resolve()
	if err != nil {
		return nil, err
	}
	return u.pipelines.Intake.resolve(u, resolution, instances, tags, source)
}
