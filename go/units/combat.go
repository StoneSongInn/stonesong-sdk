package units

import (
	"github.com/ashahide/tabletopsdk/go/engine"
	"github.com/ashahide/tabletopsdk/go/rng"
	"github.com/ashahide/tabletopsdk/go/specerr"
)

// ActionResult is the outcome of an action. Its JSON encoding is the action
// result defined in spec/units.md; Damage and Intake are nil (null) when no
// damage was dealt.
type ActionResult struct {
	// Check is the result of the action's check.
	Check *engine.CheckResult `json:"check"`
	// Damage is the damage dealt, or nil.
	Damage *engine.DamageResult `json:"damage"`
	// Intake is the target's intake result, or nil.
	Intake *IntakeResult `json:"intake"`
}

// ActCallOptions are the optional arguments of Unit.Act.
type ActCallOptions struct {
	// Modifiers apply after the actor's own modifiers, to the check and the
	// damage.
	Modifiers []*engine.Modifier
	// Variables replace the actor's resolved stats of the same name.
	Variables map[string]int64
	// Source is the random source for the check and the damage; nil means a
	// new rng.SystemRandom.
	Source rng.RandomSource
}

// Act performs the action called name against target, as "Actions" in
// spec/units.md defines: an unknown name is specerr.UnknownAction; the actor
// and then the target are resolved; the check's target number is the
// target's value of the action's against stat (specerr.UnknownVariable,
// subject the action, if it has none); the check goes through the actor's
// check pipeline with the definition's tags plus "vs.<tag>" for each of the
// target's tags; if the action has damage parts whose when tag (if any) the
// check result has, and the check did not fail, they are rolled through the
// actor's damage pipeline with the same source and taken by the target
// through its intake pipeline.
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
	var targetNumber *int64
	if action.against != "" {
		value, ok := targetValues[action.against]
		if !ok {
			return nil, &specerr.Error{Code: specerr.UnknownVariable, Position: specerr.NoPosition, Subject: name}
		}
		targetNumber = &value
	}
	for key, value := range opts.Variables {
		variables[key] = value
	}
	modifiers := append(append([]*engine.Modifier{}, u.modifiers...), opts.Modifiers...)
	definition := action.check
	tags := definition.Tags()
	for _, tag := range target.tags {
		tags = append(tags, "vs."+tag)
	}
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
	check, err := u.pipelines.Check.Resolve(request, source)
	if err != nil {
		return nil, err
	}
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
	if len(parts) == 0 || (check.Success != nil && !*check.Success) {
		return &ActionResult{Check: check}, nil
	}
	damageRequest, err := engine.NewDamageRequest(name, parts, engine.DamageOptions{
		Tags:      check.Tags,
		Modifiers: modifiers,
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
		instances[i] = DamageInstance{Type: part.Type, Amount: part.Amount}
	}
	intake, err := target.TakeDamage(instances)
	if err != nil {
		return nil, err
	}
	return &ActionResult{Check: check, Damage: damage, Intake: intake}, nil
}

// TakeDamage applies damage to the unit through its intake pipeline, as
// "Taking damage" in spec/units.md defines. A unit whose template has no
// damage entry is specerr.InvalidDefinition (subject: the unit's id),
// checked first; an instance whose type is not a damage type or whose
// amount is negative or outside the safe range is specerr.InvalidAmount (no
// subject). The unit is then resolved, and errors from resolution and hooks
// are returned as they are.
func (u *Unit) TakeDamage(instances []DamageInstance) (*IntakeResult, error) {
	if u.template.damage == nil {
		return nil, invalid(u.id)
	}
	for _, instance := range instances {
		if !engine.IsDamageType(instance.Type) || instance.Amount < 0 || instance.Amount > rng.MaxSafeInteger {
			return nil, specerr.New(specerr.InvalidAmount, specerr.NoPosition)
		}
	}
	resolution, err := u.Resolve()
	if err != nil {
		return nil, err
	}
	return u.pipelines.Intake.resolve(u, resolution, instances)
}
