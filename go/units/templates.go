// Package units implements units (layer 3) of stonesong-sdk: unit templates,
// the units made from them, actions, and taking damage through the intake
// pipeline, as specified in spec/units.md.
//
// Units know nothing about any particular game and do not depend on
// rulesets: a ruleset (or the caller) supplies the UnitTemplate.
//
//	template, _ := units.UnitTemplateFromMap(map[string]any{
//		"stats": map[string]any{
//			"ability.dex":     map[string]any{"base": 10},
//			"ability.dex_mod": map[string]any{"formula": "(ability.dex - 10) / 2"},
//		},
//		"checks": map[string]any{"initiative": map[string]any{"roll": "1d20 + ability.dex_mod"}},
//	})
//	scout, _ := units.UnitFromMap(map[string]any{
//		"id":    "scout",
//		"stats": map[string]any{"ability.dex": map[string]any{"base": 16}},
//	}, template, nil)
//	result, _ := scout.Check("initiative", units.CheckCallOptions{Source: rng.NewXoshiro128StarStar(42)})
//	fmt.Println(result.Total) // 18
//
// Errors are *specerr.Error values, as for the engine.
package units

import (
	"errors"
	"sort"

	"github.com/StoneSongInn/stonesong-sdk/go/dice"
	"github.com/StoneSongInn/stonesong-sdk/go/engine"
	"github.com/StoneSongInn/stonesong-sdk/go/specerr"
)

// invalid returns specerr.InvalidDefinition with subject and no position.
func invalid(subject string) *specerr.Error {
	return &specerr.Error{Code: specerr.InvalidDefinition, Position: specerr.NoPosition, Subject: subject}
}

// parse parses text, attaching subject to parse errors.
func parse(text, subject string) (*dice.Expression, error) {
	expr, err := dice.Parse(text)
	if err != nil {
		return nil, specerr.WithSubject(err, subject)
	}
	return expr, nil
}

// bound parses a dice-free resource bound.
func bound(text, subject string) (*dice.Expression, error) {
	expr, err := parse(text, subject)
	if err != nil {
		return nil, err
	}
	if nodes := expr.DiceNodes(); len(nodes) > 0 {
		return nil, &specerr.Error{Code: specerr.DiceNotAllowed, Position: nodes[0].Pos, Subject: subject}
	}
	return expr, nil
}

// tagSet converts a list of names, as []string or a decoded JSON array, to a
// sorted list without duplicates.
func tagSet(v any) ([]string, bool) {
	var names []string
	switch x := v.(type) {
	case []string:
		names = x
	case []any:
		for _, item := range x {
			s, ok := item.(string)
			if !ok {
				return nil, false
			}
			names = append(names, s)
		}
	default:
		return nil, false
	}
	set := map[string]struct{}{}
	for _, name := range names {
		if !engine.IsName(name) {
			return nil, false
		}
		set[name] = struct{}{}
	}
	return sortedKeys(set), true
}

// sortedKeys returns the keys of m in ascending order, never nil.
func sortedKeys[V any](m map[string]V) []string {
	keys := make([]string, 0, len(m))
	for key := range m {
		keys = append(keys, key)
	}
	sort.Strings(keys)
	return keys
}

// hasOnly reports whether every key of m is in allowed.
func hasOnly(m map[string]any, allowed ...string) bool {
	for key := range m {
		found := false
		for _, a := range allowed {
			if key == a {
				found = true
				break
			}
		}
		if !found {
			return false
		}
	}
	return true
}

// ResourceDefinition is a resource every unit of a template has, with
// bounds that are dice-free formulas over the unit's stats, and optionally an
// initial amount.
type ResourceDefinition struct {
	name                      string
	maximum, minimum, initial *dice.Expression
}

// NewResourceDefinition creates a resource definition; pass "0" for the
// default minimum. It fails with specerr.InvalidDefinition for an invalid
// name, the parse error of a bound, or specerr.DiceNotAllowed, each with the
// resource's name as subject. maximum is checked before minimum.
func NewResourceDefinition(name, maximum, minimum string) (*ResourceDefinition, error) {
	if !engine.IsName(name) {
		return nil, invalid(name)
	}
	maxExpr, err := bound(maximum, name)
	if err != nil {
		return nil, err
	}
	minExpr, err := bound(minimum, name)
	if err != nil {
		return nil, err
	}
	return &ResourceDefinition{name: name, maximum: maxExpr, minimum: minExpr}, nil
}

// Name returns the resource's name.
func (d *ResourceDefinition) Name() string { return d.name }

// Maximum returns the expression of the highest allowed amount.
func (d *ResourceDefinition) Maximum() *dice.Expression { return d.maximum }

// Minimum returns the expression of the lowest allowed amount.
func (d *ResourceDefinition) Minimum() *dice.Expression { return d.minimum }

// Initial returns the expression of the starting amount, used while a unit's
// amount was never set, or nil to start at the maximum.
func (d *ResourceDefinition) Initial() *dice.Expression { return d.initial }

// WithInitial returns a copy of the definition whose starting amount is the
// dice-free expression initial. It fails with the parse error of initial or
// specerr.DiceNotAllowed, with the resource's name as subject.
func (d *ResourceDefinition) WithInitial(initial string) (*ResourceDefinition, error) {
	expr, err := bound(initial, d.name)
	if err != nil {
		return nil, err
	}
	out := *d
	out.initial = expr
	return &out, nil
}

// ToMap returns the definition's normalized form, {"maximum", "minimum"},
// plus "initial" when given.
func (d *ResourceDefinition) ToMap() map[string]any {
	m := map[string]any{"maximum": d.maximum.Text(), "minimum": d.minimum.Text()}
	if d.initial != nil {
		m["initial"] = d.initial.Text()
	}
	return m
}

// CheckDefinitionOptions are the optional fields of a check definition.
type CheckDefinitionOptions struct {
	// Tags may be targeted by modifiers with "#tag".
	Tags []string
	// Comparator says how the total is compared; "" means engine.AtLeast.
	Comparator engine.Comparator
}

// CheckDefinition is a named check: its roll, tags, and comparator.
type CheckDefinition struct {
	name       string
	roll       *dice.Expression
	tags       []string
	comparator engine.Comparator
}

// NewCheckDefinition creates a check definition. It fails with
// specerr.InvalidDefinition for an invalid name, tag, or comparator, or with
// the parse error of roll, each with the check's name as subject. The roll
// may contain dice.
func NewCheckDefinition(name, roll string, opts CheckDefinitionOptions) (*CheckDefinition, error) {
	comparator := opts.Comparator
	if comparator == "" {
		comparator = engine.AtLeast
	}
	return newCheckDefinition(name, roll, append([]string{}, opts.Tags...), comparator)
}

// newCheckDefinition validates raw values: roll must be a string, tags a
// list of names, and comparator a valid comparator.
func newCheckDefinition(name string, roll, tags, comparator any) (*CheckDefinition, error) {
	rollText, rollOK := roll.(string)
	tagList, tagsOK := tagSet(tags)
	comparatorText, comparatorOK := comparator.(engine.Comparator)
	if text, ok := comparator.(string); ok {
		comparatorText, comparatorOK = engine.Comparator(text), true
	}
	if !engine.IsName(name) || !rollOK || !tagsOK || !comparatorOK || !comparatorText.Valid() {
		return nil, invalid(name)
	}
	expr, err := parse(rollText, name)
	if err != nil {
		return nil, err
	}
	return &CheckDefinition{name: name, roll: expr, tags: tagList, comparator: comparatorText}, nil
}

// checkDefinitionFromMap creates a check definition from its serialized
// form; structural errors are specerr.InvalidDefinition and parse errors
// keep their code, all with the check's name as subject.
func checkDefinitionFromMap(name string, raw any) (*CheckDefinition, error) {
	spec, ok := raw.(map[string]any)
	if !engine.IsName(name) || !ok || !hasOnly(spec, checkFields...) {
		return nil, invalid(name)
	}
	var tags any = []string{}
	if value, present := spec["tags"]; present {
		tags = value
	}
	var comparator any = engine.AtLeast
	if value, present := spec["comparator"]; present {
		comparator = value
	}
	return newCheckDefinition(name, spec["roll"], tags, comparator)
}

// Name returns the check's name.
func (d *CheckDefinition) Name() string { return d.name }

// Roll returns the check's roll expression.
func (d *CheckDefinition) Roll() *dice.Expression { return d.roll }

// Tags returns the check's tags, sorted.
func (d *CheckDefinition) Tags() []string { return append([]string{}, d.tags...) }

// Comparator returns the check's comparator.
func (d *CheckDefinition) Comparator() engine.Comparator { return d.comparator }

// ToMap returns the definition's normalized form, {"roll", "tags",
// "comparator"}.
func (d *CheckDefinition) ToMap() map[string]any {
	return map[string]any{"roll": d.roll.Text(), "tags": d.Tags(), "comparator": string(d.comparator)}
}

// ActionPart is a damage part an action deals: an engine damage part, plus
// When, a tag the check result must have for the part to be dealt ("" means
// always).
type ActionPart struct {
	// Type is the damage type, a name without dots.
	Type string
	// Roll is the part's roll.
	Roll *dice.Expression
	// Tags are the part's tags, sorted, without duplicates.
	Tags []string
	// When is a tag the check result must have; "" means none.
	When string
}

// ToMap returns the part's normalized form: "type", "roll", "tags", and
// "when" only when set.
func (p ActionPart) ToMap() map[string]any {
	m := map[string]any{"type": p.Type, "roll": p.Roll.Text(), "tags": append([]string{}, p.Tags...)}
	if p.When != "" {
		m["when"] = p.When
	}
	return m
}

// ActionSave is the saving throw of a save action: the target makes its
// check named Check against a target number from DC, a dice-free expression
// over the actor's stats.
type ActionSave struct {
	// Check is the name of the target's check.
	Check string
	// DC is the dice-free expression of the target number.
	DC *dice.Expression
}

// Values of ActionDefinition.OnSuccess: what a successful save takes.
const (
	// OnSuccessNone means a successful save takes no damage (the default).
	OnSuccessNone = "none"
	// OnSuccessHalf means a successful save takes each part halved,
	// rounding down.
	OnSuccessHalf = "half"
)

// ActionDefinition is something a unit does to a target: either a check the
// actor makes, optionally against a stat of the target, or a save the target
// makes; then damage parts and conditions when it lands. See "Actions" in
// spec/units.md. Create one with ActionDefinitionFromMap.
type ActionDefinition struct {
	name       string
	check      *CheckDefinition
	against    string
	save       *ActionSave
	onSuccess  string
	damage     []ActionPart
	conditions []string
}

var (
	actionFields     = []string{"check", "against", "save", "on_success", "damage", "conditions"}
	actionPartFields = []string{"type", "roll", "tags", "when"}
)

// ActionDefinitionFromMap creates an action definition from its serialized
// form, as decoded by encoding/json. An unknown field, neither or both of
// check and save, an invalid against (or one with save), on_success (other
// than "none" or "half", or without save), save, conditions, part, or when
// is specerr.InvalidDefinition; then the check (or the save's dc, which must
// be dice-free: specerr.DiceNotAllowed) and each part's roll are parsed in
// order, keeping their errors. Every error has the action's name as
// subject. Condition names are checked when the action is performed.
func ActionDefinitionFromMap(name string, m map[string]any) (*ActionDefinition, error) {
	fail := invalid(name)
	if !engine.IsName(name) || m == nil || !hasOnly(m, actionFields...) {
		return nil, fail
	}
	rawCheck, hasCheck := m["check"]
	rawSave, hasSave := m["save"]
	if hasCheck == hasSave {
		return nil, fail
	}
	against := ""
	if raw := m["against"]; raw != nil {
		text, ok := raw.(string)
		if !ok || !engine.IsName(text) || hasSave {
			return nil, fail
		}
		against = text
	}
	onSuccess := ""
	if raw, present := m["on_success"]; present {
		text, _ := raw.(string)
		if !hasSave || (text != OnSuccessNone && text != OnSuccessHalf) {
			return nil, fail
		}
		onSuccess = text
	}
	var saveCheck, saveDC string
	if hasSave {
		save, ok := rawSave.(map[string]any)
		if !ok || len(save) != 2 {
			return nil, fail
		}
		check, checkOK := save["check"].(string)
		dc, dcOK := save["dc"].(string)
		if !checkOK || !dcOK || !engine.IsName(check) {
			return nil, fail
		}
		saveCheck, saveDC = check, dc
		if onSuccess == "" {
			onSuccess = OnSuccessNone
		}
	}
	var parts []any
	if raw, present := m["damage"]; present {
		list, ok := raw.([]any)
		if !ok {
			return nil, fail
		}
		parts = list
	}
	var conditions []string
	if raw, present := m["conditions"]; present {
		list, ok := tagSet(raw)
		if !ok {
			return nil, fail
		}
		conditions = list
	}
	type partSpec struct {
		kind, roll, when string
		tags             []string
	}
	specs := make([]partSpec, len(parts))
	for i, raw := range parts {
		part, ok := raw.(map[string]any)
		if !ok || !hasOnly(part, actionPartFields...) {
			return nil, fail
		}
		kind, _ := part["type"].(string)
		roll, rollOK := part["roll"].(string)
		if !engine.IsDamageType(kind) || !rollOK {
			return nil, fail
		}
		var tags any = []any{}
		if value, present := part["tags"]; present {
			tags = value
		}
		tagList, ok := tagSet(tags)
		if !ok {
			return nil, fail
		}
		when := ""
		if value := part["when"]; value != nil {
			text, ok := value.(string)
			if !ok || !engine.IsName(text) {
				return nil, fail
			}
			when = text
		}
		specs[i] = partSpec{kind: kind, roll: roll, when: when, tags: tagList}
	}
	definition := &ActionDefinition{name: name, against: against, onSuccess: onSuccess, conditions: conditions}
	if hasSave {
		dc, err := bound(saveDC, name)
		if err != nil {
			return nil, err
		}
		definition.save = &ActionSave{Check: saveCheck, DC: dc}
	} else {
		check, err := checkDefinitionFromMap(name, rawCheck)
		if err != nil {
			return nil, err
		}
		definition.check = check
	}
	definition.damage = make([]ActionPart, len(specs))
	for i, spec := range specs {
		roll, err := parse(spec.roll, name)
		if err != nil {
			return nil, err
		}
		definition.damage[i] = ActionPart{Type: spec.kind, Roll: roll, Tags: spec.tags, When: spec.when}
	}
	return definition, nil
}

// Name returns the action's name.
func (d *ActionDefinition) Name() string { return d.name }

// Check returns the check the actor makes, or nil for a save action.
func (d *ActionDefinition) Check() *CheckDefinition { return d.check }

// Against returns the target stat whose value is the check's target number
// and true, or "" and false if none.
func (d *ActionDefinition) Against() (string, bool) { return d.against, d.against != "" }

// Save returns a copy of the save the target makes, or nil for an action
// with a check.
func (d *ActionDefinition) Save() *ActionSave {
	if d.save == nil {
		return nil
	}
	save := *d.save
	return &save
}

// OnSuccess returns what a successful save takes, OnSuccessNone or
// OnSuccessHalf, or "" for an action with a check.
func (d *ActionDefinition) OnSuccess() string { return d.onSuccess }

// Damage returns a copy of the damage parts, in order.
func (d *ActionDefinition) Damage() []ActionPart { return append([]ActionPart{}, d.damage...) }

// Conditions returns the conditions added to the target when the action
// lands, sorted, without duplicates.
func (d *ActionDefinition) Conditions() []string { return append([]string{}, d.conditions...) }

// ToMap returns the action's normalized form: "check" (normalized) and
// "against" only when set, or "save" ({"check", "dc"}) and "on_success";
// then "damage", and "conditions" only when not empty.
func (d *ActionDefinition) ToMap() map[string]any {
	damage := make([]any, len(d.damage))
	for i, part := range d.damage {
		damage[i] = part.ToMap()
	}
	m := map[string]any{"damage": damage}
	if d.save != nil {
		m["save"] = map[string]any{"check": d.save.Check, "dc": d.save.DC.Text()}
		m["on_success"] = d.onSuccess
	} else {
		m["check"] = d.check.ToMap()
	}
	if d.against != "" {
		m["against"] = d.against
	}
	if len(d.conditions) > 0 {
		m["conditions"] = d.Conditions()
	}
	return m
}

// DamageEntry names where damage goes: each buffer resource in order, then
// Resource. See "Taking damage" in spec/units.md.
type DamageEntry struct {
	// Resource is the resource damage is finally taken from.
	Resource string
	// Buffers are resources spent first, in order.
	Buffers []string
}

// ToMap returns the entry's normalized form, {"resource", "buffers"}.
func (e *DamageEntry) ToMap() map[string]any {
	return map[string]any{"resource": e.Resource, "buffers": append([]string{}, e.Buffers...)}
}

// UnitTemplate holds default stats, resource definitions, check
// definitions, action definitions, condition definitions, and the damage
// entry shared by units. It
// is immutable. Formulas may name stats that only units define; whether
// every variable exists is checked when a unit is resolved.
type UnitTemplate struct {
	stats      map[string]*engine.Stat
	resources  map[string]*ResourceDefinition
	checks     map[string]*CheckDefinition
	actions    map[string]*ActionDefinition
	conditions map[string]*ConditionDefinition
	damage     *DamageEntry
}

// errNil is returned for nil elements passed to typed constructors.
var errNil = errors.New("units: nil element")

// byName indexes items by name; a repeated name is
// specerr.InvalidDefinition with that name as subject.
func byName[T any](items []*T, name func(*T) string) (map[string]*T, error) {
	out := make(map[string]*T, len(items))
	for _, item := range items {
		if item == nil {
			return nil, errNil
		}
		n := name(item)
		if _, dup := out[n]; dup {
			return nil, invalid(n)
		}
		out[n] = item
	}
	return out, nil
}

// TemplateOptions are the optional parts of a unit template.
type TemplateOptions struct {
	// Actions are the template's action definitions.
	Actions []*ActionDefinition
	// Conditions are the template's condition definitions.
	Conditions []*ConditionDefinition
	// Damage says where damage goes; nil means units cannot take damage.
	Damage *DamageEntry
	// Partial lets Damage name resources, and condition includes name
	// conditions, that the template does not define, as in a ruleset
	// document whose entries may be inherited.
	Partial bool
}

// NewUnitTemplate creates a template without actions or a damage entry. Two
// stats, resources, or checks with the same name are
// specerr.InvalidDefinition with that name as subject.
func NewUnitTemplate(stats []*engine.Stat, resources []*ResourceDefinition, checks []*CheckDefinition) (*UnitTemplate, error) {
	return NewUnitTemplateWith(stats, resources, checks, TemplateOptions{})
}

// NewUnitTemplateWith creates a template with optional actions, conditions,
// and a damage entry. Two entries of a kind with the same name are
// specerr.InvalidDefinition with that name as subject; unless opts.Partial,
// condition includes are then checked (specerr.UnknownCondition, then
// specerr.CircularDependency; see "Conditions" in spec/units.md); a damage
// entry naming
// an invalid name, or (unless opts.Partial) a resource the template does not
// define, is specerr.InvalidDefinition with subject "damage".
func NewUnitTemplateWith(stats []*engine.Stat, resources []*ResourceDefinition, checks []*CheckDefinition, opts TemplateOptions) (*UnitTemplate, error) {
	statMap, err := byName(stats, (*engine.Stat).Name)
	if err != nil {
		return nil, err
	}
	resourceMap, err := byName(resources, (*ResourceDefinition).Name)
	if err != nil {
		return nil, err
	}
	checkMap, err := byName(checks, (*CheckDefinition).Name)
	if err != nil {
		return nil, err
	}
	actionMap, err := byName(opts.Actions, (*ActionDefinition).Name)
	if err != nil {
		return nil, err
	}
	conditionMap, err := byName(opts.Conditions, (*ConditionDefinition).Name)
	if err != nil {
		return nil, err
	}
	if !opts.Partial {
		if err := checkIncludes(conditionMap); err != nil {
			return nil, err
		}
	}
	var damage *DamageEntry
	if opts.Damage != nil {
		for _, name := range append([]string{opts.Damage.Resource}, opts.Damage.Buffers...) {
			if _, defined := resourceMap[name]; !engine.IsName(name) || (!opts.Partial && !defined) {
				return nil, invalid("damage")
			}
		}
		damage = &DamageEntry{Resource: opts.Damage.Resource, Buffers: append([]string{}, opts.Damage.Buffers...)}
	}
	return &UnitTemplate{
		stats: statMap, resources: resourceMap, checks: checkMap,
		actions: actionMap, conditions: conditionMap, damage: damage,
	}, nil
}

var (
	templateFields = []string{"stats", "resources", "checks", "actions", "conditions", "damage"}
	resourceFields = []string{"maximum", "minimum", "initial"}
	checkFields    = []string{"roll", "tags", "comparator"}
	damageFields   = []string{"resource", "buffers"}
)

// sectionMap returns m[key] as a map, or an empty map if key is absent.
func sectionMap(m map[string]any, key string) (map[string]any, bool) {
	raw, present := m[key]
	if !present {
		return map[string]any{}, true
	}
	section, ok := raw.(map[string]any)
	return section, ok
}

// UnitTemplateFromMap creates a template from its serialized form, as
// decoded by encoding/json (preferably with Decoder.UseNumber), validating
// in the order spec/units.md defines: stats, then resource, check, action,
// and condition definitions, each in name order, then condition includes,
// then the damage entry.
func UnitTemplateFromMap(m map[string]any) (*UnitTemplate, error) {
	return templateFromMap(m, false)
}

// PartialUnitTemplateFromMap is UnitTemplateFromMap for a ruleset
// document's entries: the damage entry may name resources, and condition
// includes conditions, that the map does not define (see
// TemplateOptions.Partial).
func PartialUnitTemplateFromMap(m map[string]any) (*UnitTemplate, error) {
	return templateFromMap(m, true)
}

func templateFromMap(m map[string]any, partial bool) (*UnitTemplate, error) {
	if m == nil || !hasOnly(m, templateFields...) {
		return nil, invalid("")
	}
	stats, statsOK := sectionMap(m, "stats")
	resources, resourcesOK := sectionMap(m, "resources")
	checks, checksOK := sectionMap(m, "checks")
	actions, actionsOK := sectionMap(m, "actions")
	conditions, conditionsOK := sectionMap(m, "conditions")
	var damage map[string]any
	damageOK := true
	if raw := m["damage"]; raw != nil {
		damage, damageOK = raw.(map[string]any)
	}
	if !statsOK || !resourcesOK || !checksOK || !actionsOK || !conditionsOK || !damageOK {
		return nil, invalid("")
	}
	block, err := engine.StatBlockFromMap(map[string]any{"stats": stats})
	if err != nil {
		return nil, err
	}
	statList := make([]*engine.Stat, 0, len(stats))
	for _, name := range block.Names() {
		stat, _ := block.Stat(name)
		statList = append(statList, stat)
	}

	resourceList := make([]*ResourceDefinition, 0, len(resources))
	for _, name := range sortedKeys(resources) {
		spec, ok := resources[name].(map[string]any)
		if !engine.IsName(name) || !ok || !hasOnly(spec, resourceFields...) {
			return nil, invalid(name)
		}
		maximum, ok := spec["maximum"].(string)
		if !ok {
			return nil, invalid(name)
		}
		minimum := "0"
		if raw, present := spec["minimum"]; present {
			if minimum, ok = raw.(string); !ok {
				return nil, invalid(name)
			}
		}
		initial, initialOK := optionalText(spec, "initial")
		if !initialOK {
			return nil, invalid(name)
		}
		definition, err := NewResourceDefinition(name, maximum, minimum)
		if err != nil {
			return nil, err
		}
		if initial != nil {
			if definition, err = definition.WithInitial(*initial); err != nil {
				return nil, err
			}
		}
		resourceList = append(resourceList, definition)
	}

	checkList := make([]*CheckDefinition, 0, len(checks))
	for _, name := range sortedKeys(checks) {
		definition, err := checkDefinitionFromMap(name, checks[name])
		if err != nil {
			return nil, err
		}
		checkList = append(checkList, definition)
	}

	actionList, err := actionsFromMap(actions)
	if err != nil {
		return nil, err
	}
	conditionList, err := conditionsFromMap(conditions)
	if err != nil {
		return nil, err
	}

	var entry *DamageEntry
	if damage != nil {
		resource, resourceOK := damage["resource"].(string)
		buffers, buffersOK := []any{}, true
		if raw, present := damage["buffers"]; present {
			buffers, buffersOK = raw.([]any)
		}
		if !hasOnly(damage, damageFields...) || !resourceOK || !buffersOK {
			return nil, invalid("damage")
		}
		entry = &DamageEntry{Resource: resource, Buffers: make([]string, len(buffers))}
		for i, raw := range buffers {
			name, ok := raw.(string)
			if !ok {
				return nil, invalid("damage")
			}
			entry.Buffers[i] = name
		}
	}
	return NewUnitTemplateWith(statList, resourceList, checkList, TemplateOptions{
		Actions: actionList, Conditions: conditionList, Damage: entry, Partial: partial,
	})
}

// actionsFromMap creates action definitions in name order.
func actionsFromMap(actions map[string]any) ([]*ActionDefinition, error) {
	out := make([]*ActionDefinition, 0, len(actions))
	for _, name := range sortedKeys(actions) {
		spec, _ := actions[name].(map[string]any)
		definition, err := ActionDefinitionFromMap(name, spec)
		if err != nil {
			return nil, err
		}
		out = append(out, definition)
	}
	return out, nil
}

// optionalText returns spec[key] as a string pointer; absent or nil is nil.
func optionalText(spec map[string]any, key string) (*string, bool) {
	raw := spec[key]
	if raw == nil {
		return nil, true
	}
	text, ok := raw.(string)
	return &text, ok
}

// ToMap returns the template's normalized form: "stats", "resources",
// "checks", "actions", and "conditions", each a map by name, and "damage"
// (nil if none).
func (t *UnitTemplate) ToMap() map[string]any {
	stats := make(map[string]any, len(t.stats))
	for name, stat := range t.stats {
		stats[name] = stat.ToMap()
	}
	resources := make(map[string]any, len(t.resources))
	for name, definition := range t.resources {
		resources[name] = definition.ToMap()
	}
	checks := make(map[string]any, len(t.checks))
	for name, definition := range t.checks {
		checks[name] = definition.ToMap()
	}
	conditions := make(map[string]any, len(t.conditions))
	for name, definition := range t.conditions {
		conditions[name] = definition.ToMap()
	}
	var damage any
	if t.damage != nil {
		damage = t.damage.ToMap()
	}
	return map[string]any{
		"stats": stats, "resources": resources, "checks": checks,
		"actions": actionMaps(t.actions), "conditions": conditions, "damage": damage,
	}
}

func actionMaps(actions map[string]*ActionDefinition) map[string]any {
	out := make(map[string]any, len(actions))
	for name, definition := range actions {
		out[name] = definition.ToMap()
	}
	return out
}

// Stats returns the default stats, in name order.
func (t *UnitTemplate) Stats() []*engine.Stat { return inOrder(t.stats) }

// Resources returns the resource definitions, in name order.
func (t *UnitTemplate) Resources() []*ResourceDefinition { return inOrder(t.resources) }

// Checks returns the check definitions, in name order.
func (t *UnitTemplate) Checks() []*CheckDefinition { return inOrder(t.checks) }

// Actions returns the action definitions, in name order.
func (t *UnitTemplate) Actions() []*ActionDefinition { return inOrder(t.actions) }

// Conditions returns the condition definitions, in name order.
func (t *UnitTemplate) Conditions() []*ConditionDefinition { return inOrder(t.conditions) }

// Damage returns a copy of the damage entry, or nil if units of this
// template cannot take damage.
func (t *UnitTemplate) Damage() *DamageEntry {
	if t.damage == nil {
		return nil
	}
	return &DamageEntry{Resource: t.damage.Resource, Buffers: append([]string{}, t.damage.Buffers...)}
}

func inOrder[V any](m map[string]V) []V {
	out := make([]V, 0, len(m))
	for _, name := range sortedKeys(m) {
		out = append(out, m[name])
	}
	return out
}

// Stat returns the default stat with the given name, if any.
func (t *UnitTemplate) Stat(name string) (*engine.Stat, bool) {
	stat, ok := t.stats[name]
	return stat, ok
}

// Resource returns the resource definition with the given name, if any.
func (t *UnitTemplate) Resource(name string) (*ResourceDefinition, bool) {
	definition, ok := t.resources[name]
	return definition, ok
}

// Check returns the check definition with the given name, if any.
func (t *UnitTemplate) Check(name string) (*CheckDefinition, bool) {
	definition, ok := t.checks[name]
	return definition, ok
}

// Action returns the action definition with the given name, if any.
func (t *UnitTemplate) Action(name string) (*ActionDefinition, bool) {
	definition, ok := t.actions[name]
	return definition, ok
}

// Condition returns the condition definition with the given name, if any.
func (t *UnitTemplate) Condition(name string) (*ConditionDefinition, bool) {
	definition, ok := t.conditions[name]
	return definition, ok
}
