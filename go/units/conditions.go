package units

import (
	"github.com/StoneSongInn/stonesong-sdk/go/engine"
	"github.com/StoneSongInn/stonesong-sdk/go/specerr"
)

// ConditionDefinitionOptions are the optional fields of a condition
// definition.
type ConditionDefinitionOptions struct {
	// Modifiers apply to the unit while the condition is active: to its
	// stats, its checks, and the damage it takes.
	Modifiers []*engine.Modifier
	// Incoming apply to an actor's check in an action targeting the unit
	// (not to saves).
	Incoming []*engine.Modifier
	// Tags are added to the unit's effective tags while active.
	Tags []string
	// Includes name other conditions that are also active while this one is.
	Includes []string
	// BlockedBy are tags: the condition cannot be added to a unit whose
	// effective tags include any of them.
	BlockedBy []string
}

// ConditionDefinition is a named state a unit can be in, such as being
// poisoned. See "Conditions" in spec/units.md. It is immutable.
type ConditionDefinition struct {
	name                      string
	modifiers, incoming       []*engine.Modifier
	tags, includes, blockedBy []string
}

var conditionFields = []string{"modifiers", "incoming", "tags", "includes", "blocked_by"}

// NewConditionDefinition creates a condition definition. An invalid name, a
// nil modifier, or a tag, include, or blocked_by entry that is not a name is
// specerr.InvalidDefinition with the condition's name as subject. Whether
// included conditions exist is checked by the template.
func NewConditionDefinition(name string, opts ConditionDefinitionOptions) (*ConditionDefinition, error) {
	tags, tagsOK := tagSet(append([]string{}, opts.Tags...))
	includes, includesOK := tagSet(append([]string{}, opts.Includes...))
	blockedBy, blockedOK := tagSet(append([]string{}, opts.BlockedBy...))
	if !engine.IsName(name) || !tagsOK || !includesOK || !blockedOK {
		return nil, invalid(name)
	}
	for _, m := range append(append([]*engine.Modifier{}, opts.Modifiers...), opts.Incoming...) {
		if m == nil {
			return nil, invalid(name)
		}
	}
	return &ConditionDefinition{
		name:      name,
		modifiers: append([]*engine.Modifier{}, opts.Modifiers...),
		incoming:  append([]*engine.Modifier{}, opts.Incoming...),
		tags:      tags,
		includes:  includes,
		blockedBy: blockedBy,
	}, nil
}

// ConditionDefinitionFromMap creates a condition definition from its
// serialized form, as decoded by encoding/json. An invalid name, an unknown
// field, or a field of the wrong form is specerr.InvalidDefinition with the
// condition's name as subject; then the modifiers and then the incoming
// modifiers are validated in order as engine modifiers, keeping their
// errors.
func ConditionDefinitionFromMap(name string, m map[string]any) (*ConditionDefinition, error) {
	if !engine.IsName(name) || m == nil || !hasOnly(m, conditionFields...) {
		return nil, invalid(name)
	}
	lists := map[string][]any{}
	for _, field := range []string{"modifiers", "incoming"} {
		if raw, present := m[field]; present {
			list, ok := raw.([]any)
			if !ok {
				return nil, invalid(name)
			}
			lists[field] = list
		}
	}
	names := map[string][]string{}
	for _, field := range []string{"tags", "includes", "blocked_by"} {
		var raw any = []string{}
		if value, present := m[field]; present {
			raw = value
		}
		list, ok := tagSet(raw)
		if !ok {
			return nil, invalid(name)
		}
		names[field] = list
	}
	modifiers := map[string][]*engine.Modifier{}
	for _, field := range []string{"modifiers", "incoming"} {
		modifiers[field] = []*engine.Modifier{}
		for _, item := range lists[field] {
			spec, _ := item.(map[string]any)
			modifier, err := engine.ModifierFromMap(spec)
			if err != nil {
				return nil, err
			}
			modifiers[field] = append(modifiers[field], modifier)
		}
	}
	return &ConditionDefinition{
		name:      name,
		modifiers: modifiers["modifiers"],
		incoming:  modifiers["incoming"],
		tags:      names["tags"],
		includes:  names["includes"],
		blockedBy: names["blocked_by"],
	}, nil
}

// Name returns the condition's name.
func (d *ConditionDefinition) Name() string { return d.name }

// Modifiers returns a copy of the modifiers that apply to the unit, in
// order.
func (d *ConditionDefinition) Modifiers() []*engine.Modifier {
	return append([]*engine.Modifier{}, d.modifiers...)
}

// Incoming returns a copy of the modifiers that apply to an actor's check
// against the unit, in order.
func (d *ConditionDefinition) Incoming() []*engine.Modifier {
	return append([]*engine.Modifier{}, d.incoming...)
}

// Tags returns the tags added to the unit's effective tags, sorted.
func (d *ConditionDefinition) Tags() []string { return append([]string{}, d.tags...) }

// Includes returns the names of the conditions this one includes, sorted.
func (d *ConditionDefinition) Includes() []string { return append([]string{}, d.includes...) }

// BlockedBy returns the tags that block adding the condition, sorted.
func (d *ConditionDefinition) BlockedBy() []string { return append([]string{}, d.blockedBy...) }

// ToMap returns the definition's normalized form: all five fields, each
// modifier with all seven fields.
func (d *ConditionDefinition) ToMap() map[string]any {
	modifierMaps := func(list []*engine.Modifier) []any {
		out := make([]any, len(list))
		for i, m := range list {
			out[i] = m.ToMap()
		}
		return out
	}
	return map[string]any{
		"modifiers":  modifierMaps(d.modifiers),
		"incoming":   modifierMaps(d.incoming),
		"tags":       d.Tags(),
		"includes":   d.Includes(),
		"blocked_by": d.BlockedBy(),
	}
}

// checkIncludes reports the first include, in condition then include name
// order, that conditions does not define (specerr.UnknownCondition, subject
// the include), then the first condition in name order that reaches itself
// through includes (specerr.CircularDependency, subject that condition).
func checkIncludes(conditions map[string]*ConditionDefinition) error {
	names := sortedKeys(conditions)
	for _, name := range names {
		for _, included := range conditions[name].includes {
			if _, ok := conditions[included]; !ok {
				return &specerr.Error{Code: specerr.UnknownCondition, Position: specerr.NoPosition, Subject: included}
			}
		}
	}
	for _, name := range names {
		if reaches(conditions, name, name, map[string]bool{}) {
			return &specerr.Error{Code: specerr.CircularDependency, Position: specerr.NoPosition, Subject: name}
		}
	}
	return nil
}

func reaches(conditions map[string]*ConditionDefinition, from, goal string, seen map[string]bool) bool {
	for _, included := range conditions[from].includes {
		if included == goal {
			return true
		}
		if !seen[included] {
			seen[included] = true
			if reaches(conditions, included, goal, seen) {
				return true
			}
		}
	}
	return false
}

// conditionsFromMap creates condition definitions in name order.
func conditionsFromMap(conditions map[string]any) ([]*ConditionDefinition, error) {
	out := make([]*ConditionDefinition, 0, len(conditions))
	for _, name := range sortedKeys(conditions) {
		spec, _ := conditions[name].(map[string]any)
		definition, err := ConditionDefinitionFromMap(name, spec)
		if err != nil {
			return nil, err
		}
		out = append(out, definition)
	}
	return out, nil
}

func unknownCondition(name string) *specerr.Error {
	return &specerr.Error{Code: specerr.UnknownCondition, Position: specerr.NoPosition, Subject: name}
}

// Conditions returns a copy of the unit's own conditions, in the order given
// and added; ActiveConditions adds those they include.
func (u *Unit) Conditions() []string { return append([]string{}, u.conditions...) }

// ActiveConditions returns the conditions in effect: the unit's own and,
// transitively, every condition they include, each once, in name order.
func (u *Unit) ActiveConditions() []string {
	active := map[string]struct{}{}
	pending := append([]string{}, u.conditions...)
	for len(pending) > 0 {
		name := pending[len(pending)-1]
		pending = pending[:len(pending)-1]
		if _, seen := active[name]; seen {
			continue
		}
		active[name] = struct{}{}
		if definition := u.template.conditions[name]; definition != nil {
			pending = append(pending, definition.includes...)
		}
	}
	return sortedKeys(active)
}

// EffectiveTags returns the unit's own tags plus, for each active
// condition, "condition.<name>" and the condition's tags, sorted, without
// duplicates. Hooks and "vs.<tag>" check tags use these.
func (u *Unit) EffectiveTags() []string {
	tags := map[string]struct{}{}
	for _, tag := range u.tags {
		tags[tag] = struct{}{}
	}
	for _, name := range u.ActiveConditions() {
		tags["condition."+name] = struct{}{}
		for _, tag := range u.template.conditions[name].tags {
			tags[tag] = struct{}{}
		}
	}
	return sortedKeys(tags)
}

// effectiveModifiers returns the unit's own modifiers, then each active
// condition's modifiers, in name order of the conditions.
func (u *Unit) effectiveModifiers() []*engine.Modifier {
	out := append([]*engine.Modifier{}, u.modifiers...)
	for _, name := range u.ActiveConditions() {
		out = append(out, u.template.conditions[name].modifiers...)
	}
	return out
}

// incomingModifiers returns each active condition's incoming modifiers, in
// name order of the conditions.
func (u *Unit) incomingModifiers() []*engine.Modifier {
	out := []*engine.Modifier{}
	for _, name := range u.ActiveConditions() {
		out = append(out, u.template.conditions[name].incoming...)
	}
	return out
}

// AddCondition appends the condition called name to the unit's conditions
// and returns true, or returns false without adding it if the unit already
// has it or its effective tags include one of the condition's blocked_by
// tags. An undefined name is specerr.UnknownCondition.
func (u *Unit) AddCondition(name string) (bool, error) {
	definition, ok := u.template.conditions[name]
	if !ok {
		return false, unknownCondition(name)
	}
	for _, have := range u.conditions {
		if have == name {
			return false, nil
		}
	}
	effective := map[string]struct{}{}
	for _, tag := range u.EffectiveTags() {
		effective[tag] = struct{}{}
	}
	for _, tag := range definition.blockedBy {
		if _, blocked := effective[tag]; blocked {
			return false, nil
		}
	}
	u.conditions = append(u.conditions, name)
	return true, nil
}

// RemoveCondition removes the condition called name from the unit's own
// conditions and reports whether it was there. Conditions active only
// through includes cannot be removed on their own.
func (u *Unit) RemoveCondition(name string) bool {
	for i, have := range u.conditions {
		if have == name {
			u.conditions = append(u.conditions[:i:i], u.conditions[i+1:]...)
			return true
		}
	}
	return false
}
