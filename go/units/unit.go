package units

import (
	"errors"
	"sort"

	"github.com/StoneSongInn/stonesong-sdk/go/dice"
	"github.com/StoneSongInn/stonesong-sdk/go/engine"
	"github.com/StoneSongInn/stonesong-sdk/go/rng"
	"github.com/StoneSongInn/stonesong-sdk/go/specerr"
)

// ResourceEntryOptions are the optional fields of a resource entry. Nil
// means absent.
type ResourceEntryOptions struct {
	// Current is the resource's amount; nil means not yet set.
	Current *int64
	// Maximum replaces the template's maximum, as dice-free expression text.
	Maximum *string
	// Minimum replaces the template's minimum, as dice-free expression text.
	Minimum *string
}

// ResourceEntry is a unit's own data for one resource: its amount and any
// bounds that replace the template's.
type ResourceEntry struct {
	name             string
	current          *int64
	maximum, minimum *dice.Expression
}

// NewResourceEntry creates a resource entry. It fails with
// specerr.InvalidDefinition for an invalid name or a current amount outside
// the safe range, the parse error of a bound, or specerr.DiceNotAllowed,
// each with the resource's name as subject. Maximum is checked before
// Minimum.
func NewResourceEntry(name string, opts ResourceEntryOptions) (*ResourceEntry, error) {
	if !engine.IsName(name) {
		return nil, invalid(name)
	}
	entry := &ResourceEntry{name: name}
	if opts.Current != nil {
		current, ok := engine.SafeInt(*opts.Current)
		if !ok {
			return nil, invalid(name)
		}
		entry.current = &current
	}
	var err error
	if opts.Maximum != nil {
		if entry.maximum, err = bound(*opts.Maximum, name); err != nil {
			return nil, err
		}
	}
	if opts.Minimum != nil {
		if entry.minimum, err = bound(*opts.Minimum, name); err != nil {
			return nil, err
		}
	}
	return entry, nil
}

// Name returns the resource's name.
func (e *ResourceEntry) Name() string { return e.name }

// Current returns the entry's amount and true, or 0 and false if not set.
func (e *ResourceEntry) Current() (int64, bool) {
	if e.current == nil {
		return 0, false
	}
	return *e.current, true
}

// Maximum returns the entry's maximum, or nil to use the template's.
func (e *ResourceEntry) Maximum() *dice.Expression { return e.maximum }

// Minimum returns the entry's minimum, or nil to use the template's.
func (e *ResourceEntry) Minimum() *dice.Expression { return e.minimum }

// ResourceState is a resource's resolved amount and bounds.
type ResourceState struct {
	// Current is the clamped amount.
	Current int64 `json:"current"`
	// Minimum is the lowest allowed amount.
	Minimum int64 `json:"minimum"`
	// Maximum is the highest allowed amount.
	Maximum int64 `json:"maximum"`
}

// UnitResolution is a unit's resolved stats and resources. Its JSON encoding
// is the resolution result defined in spec/units.md.
type UnitResolution struct {
	// Stats are the stat outcomes, by name.
	Stats map[string]*engine.ModifierOutcome `json:"stats"`
	// Resources are the resource states, by name.
	Resources map[string]ResourceState `json:"resources"`
}

// UnitOptions are the optional fields of a unit.
type UnitOptions struct {
	// Template supplies shared definitions; nil means an empty template.
	Template *UnitTemplate
	// Name is the display name.
	Name string
	// Tags are descriptive labels; they do not affect modifier matching.
	Tags []string
	// Stats are added to, or replace by name, the template's stats.
	Stats []*engine.Stat
	// Resources are the unit's resource entries.
	Resources []*ResourceEntry
	// Actions are added to, or replace by name, the template's actions.
	Actions []*ActionDefinition
	// Modifiers apply to the unit's stats, checks, actions, and damage.
	Modifiers []*engine.Modifier
	// Conditions are the unit's active conditions, each defined by the
	// template; duplicates are dropped, keeping the first.
	Conditions []string
	// Pipelines resolve the unit's checks, damage, and damage taken; nil
	// means NewPipelines().
	Pipelines *Pipelines
}

// Unit is a game entity made from a template and its own data. It is
// mutable and not safe for concurrent use. Every operation resolves the unit
// first, so it sees current stats and resource bounds.
type Unit struct {
	id         string
	name       string
	tags       []string
	template   *UnitTemplate
	own        map[string]*engine.Stat
	block      *engine.StatBlock
	entries    map[string]*ResourceEntry
	resources  []string
	current    map[string]int64
	actions    map[string]*ActionDefinition
	modifiers  []*engine.Modifier
	conditions []string
	pipelines  *Pipelines
}

var emptyTemplate = &UnitTemplate{
	stats:      map[string]*engine.Stat{},
	resources:  map[string]*ResourceDefinition{},
	checks:     map[string]*CheckDefinition{},
	actions:    map[string]*ActionDefinition{},
	conditions: map[string]*ConditionDefinition{},
}

// NewUnit creates a unit, validating in the order spec/units.md defines: the
// unit's own fields (specerr.InvalidDefinition, subject: id), its stats
// merged with the template's, then its resource entries in name order (a
// repeated entry, or an entry without a maximum and without a template
// definition, is specerr.InvalidDefinition with the resource as subject),
// then its actions (a repeated name is specerr.InvalidDefinition with that
// name as subject), then its conditions in order (a name the template does
// not define is specerr.UnknownCondition with that name as subject;
// duplicates are dropped, keeping the first). A condition one of the unit's
// own tags blocks is kept: blocking applies only in AddCondition.
func NewUnit(id string, opts UnitOptions) (*Unit, error) {
	tags, ok := tagSet(append([]string{}, opts.Tags...))
	if !engine.IsName(id) || !ok {
		return nil, invalid(id)
	}
	template := opts.Template
	if template == nil {
		template = emptyTemplate
	}
	own, err := byName(opts.Stats, (*engine.Stat).Name)
	if err != nil {
		return nil, err
	}
	merged := make([]*engine.Stat, 0, len(template.stats)+len(own))
	for name, stat := range template.stats {
		if _, replaced := own[name]; !replaced {
			merged = append(merged, stat)
		}
	}
	for _, stat := range own {
		merged = append(merged, stat)
	}
	block, err := engine.NewStatBlock(merged)
	if err != nil {
		return nil, err
	}

	sortedEntries := append([]*ResourceEntry{}, opts.Resources...)
	for _, entry := range sortedEntries {
		if entry == nil {
			return nil, errNil
		}
	}
	sort.SliceStable(sortedEntries, func(a, b int) bool { return sortedEntries[a].name < sortedEntries[b].name })
	entries := map[string]*ResourceEntry{}
	for _, entry := range sortedEntries {
		_, defined := template.resources[entry.name]
		if _, dup := entries[entry.name]; dup || (!defined && entry.maximum == nil) {
			return nil, invalid(entry.name)
		}
		entries[entry.name] = entry
	}
	actions, err := byName(opts.Actions, (*ActionDefinition).Name)
	if err != nil {
		return nil, err
	}
	for _, m := range opts.Modifiers {
		if m == nil {
			return nil, errNil
		}
	}
	conditions := []string{}
	seen := map[string]bool{}
	for _, condition := range opts.Conditions {
		if _, defined := template.conditions[condition]; !defined {
			return nil, unknownCondition(condition)
		}
		if !seen[condition] {
			seen[condition] = true
			conditions = append(conditions, condition)
		}
	}

	pipelines := opts.Pipelines
	if pipelines == nil {
		pipelines = NewPipelines()
	}
	names := map[string]struct{}{}
	for name := range template.resources {
		names[name] = struct{}{}
	}
	current := map[string]int64{}
	for name, entry := range entries {
		names[name] = struct{}{}
		if entry.current != nil {
			current[name] = *entry.current
		}
	}
	return &Unit{
		id:         id,
		name:       opts.Name,
		tags:       tags,
		template:   template,
		own:        own,
		block:      block,
		entries:    entries,
		resources:  sortedKeys(names),
		current:    current,
		actions:    actions,
		modifiers:  append([]*engine.Modifier{}, opts.Modifiers...),
		conditions: conditions,
		pipelines:  pipelines,
	}, nil
}

var (
	unitFields  = []string{"id", "name", "tags", "stats", "resources", "actions", "modifiers", "conditions"}
	entryFields = []string{"current", "maximum", "minimum"}
)

// UnitFromMap creates a unit from its serialized form, as decoded by
// encoding/json (preferably with Decoder.UseNumber), validating in the order
// spec/units.md defines. A nil template is an empty template; nil pipelines
// are NewPipelines().
func UnitFromMap(m map[string]any, template *UnitTemplate, pipelines *Pipelines) (*Unit, error) {
	if template == nil {
		template = emptyTemplate
	}
	id, _ := m["id"].(string)
	if m == nil || !hasOnly(m, unitFields...) || !engine.IsName(id) {
		return nil, invalid(id)
	}
	name, nameOK := "", true
	if raw, present := m["name"]; present {
		name, nameOK = raw.(string)
	}
	var tags any = []string{}
	if raw, present := m["tags"]; present {
		tags = raw
	}
	tagList, tagsOK := tagSet(tags)
	stats, statsOK := sectionMap(m, "stats")
	resources, resourcesOK := sectionMap(m, "resources")
	actions, actionsOK := sectionMap(m, "actions")
	var rawModifiers []map[string]any
	modifiersOK := true
	if raw, present := m["modifiers"]; present {
		switch list := raw.(type) {
		case []map[string]any:
			rawModifiers = list
		case []any:
			for _, item := range list {
				spec, _ := item.(map[string]any)
				rawModifiers = append(rawModifiers, spec)
			}
		default:
			modifiersOK = false
		}
	}
	conditions, conditionsOK := []string{}, true
	if raw, present := m["conditions"]; present {
		conditions, conditionsOK = nameList(raw)
	}
	if !nameOK || !tagsOK || !statsOK || !resourcesOK || !actionsOK || !modifiersOK || !conditionsOK {
		return nil, invalid(id)
	}

	block, err := engine.StatBlockFromMap(map[string]any{"stats": stats})
	if err != nil {
		return nil, err
	}
	own := make([]*engine.Stat, 0, len(stats))
	for _, statName := range block.Names() {
		stat, _ := block.Stat(statName)
		own = append(own, stat)
	}

	entries := make([]*ResourceEntry, 0, len(resources))
	for _, res := range sortedKeys(resources) {
		spec, ok := resources[res].(map[string]any)
		if !engine.IsName(res) || !ok || !hasOnly(spec, entryFields...) {
			return nil, invalid(res)
		}
		var opts ResourceEntryOptions
		if raw, present := spec["current"]; present {
			current, ok := engine.SafeInt(raw)
			if !ok {
				return nil, invalid(res)
			}
			opts.Current = &current
		}
		if _, defined := template.resources[res]; !defined {
			if _, present := spec["maximum"]; !present {
				return nil, invalid(res)
			}
		}
		maximum, maximumOK := optionalText(spec, "maximum")
		minimum, minimumOK := optionalText(spec, "minimum")
		if !maximumOK || !minimumOK {
			return nil, invalid(res)
		}
		opts.Maximum, opts.Minimum = maximum, minimum
		entry, err := NewResourceEntry(res, opts)
		if err != nil {
			return nil, err
		}
		entries = append(entries, entry)
	}

	actionList, err := actionsFromMap(actions)
	if err != nil {
		return nil, err
	}

	modifiers := make([]*engine.Modifier, 0, len(rawModifiers))
	for _, spec := range rawModifiers {
		modifier, err := engine.ModifierFromMap(spec)
		if err != nil {
			return nil, err
		}
		modifiers = append(modifiers, modifier)
	}
	return NewUnit(id, UnitOptions{
		Template:   template,
		Name:       name,
		Tags:       tagList,
		Stats:      own,
		Resources:  entries,
		Actions:    actionList,
		Modifiers:  modifiers,
		Conditions: conditions,
		Pipelines:  pipelines,
	})
}

// ID returns the unit's id.
func (u *Unit) ID() string { return u.id }

// Name returns the unit's display name.
func (u *Unit) Name() string { return u.name }

// Tags returns the unit's tags, sorted.
func (u *Unit) Tags() []string { return append([]string{}, u.tags...) }

// Template returns the unit's template.
func (u *Unit) Template() *UnitTemplate { return u.template }

// Pipelines returns the pipelines that resolve the unit's checks, damage,
// and damage taken; hooks may be added to them.
func (u *Unit) Pipelines() *Pipelines { return u.pipelines }

// Actions returns the unit's actions, the template's and its own (which
// replace the template's by name), in name order.
func (u *Unit) Actions() []*ActionDefinition {
	merged := make(map[string]*ActionDefinition, len(u.template.actions)+len(u.actions))
	for name, action := range u.template.actions {
		merged[name] = action
	}
	for name, action := range u.actions {
		merged[name] = action
	}
	return inOrder(merged)
}

// Action returns the unit's action with the given name (its own, else the
// template's), if any.
func (u *Unit) Action(name string) (*ActionDefinition, bool) {
	if action, ok := u.actions[name]; ok {
		return action, true
	}
	return u.template.Action(name)
}

// Modifiers returns a copy of the unit's modifiers, in order.
func (u *Unit) Modifiers() []*engine.Modifier { return append([]*engine.Modifier{}, u.modifiers...) }

var zero = mustParse("0")

func mustParse(text string) *dice.Expression {
	expr, err := dice.Parse(text)
	if err != nil {
		panic(err)
	}
	return expr
}

// bounds returns the minimum and maximum expressions of resource res.
func (u *Unit) bounds(res string) (minimum, maximum *dice.Expression) {
	definition := u.template.resources[res]
	if entry := u.entries[res]; entry != nil {
		minimum, maximum = entry.minimum, entry.maximum
	}
	if minimum == nil {
		minimum = zero
		if definition != nil {
			minimum = definition.minimum
		}
	}
	if maximum == nil {
		maximum = definition.maximum // validated on creation
	}
	return minimum, maximum
}

// Resolve resolves the unit's stats, then its resource bounds in name order,
// then clamps resource amounts, as spec/units.md defines. A resource whose
// amount was never set starts at its template definition's initial amount,
// or its maximum if it has none. A failed resolution changes nothing.
func (u *Unit) Resolve() (*UnitResolution, error) {
	outcomes, err := u.block.Resolve(u.effectiveModifiers())
	if err != nil {
		return nil, err
	}
	values := make(map[string]int64, len(outcomes))
	for name, outcome := range outcomes {
		values[name] = outcome.Value
	}
	states := make(map[string]ResourceState, len(u.resources))
	for _, res := range u.resources {
		minExpr, maxExpr := u.bounds(res)
		minimum, err := engine.EvaluateDiceFree(minExpr, values, res)
		if err != nil {
			return nil, err
		}
		maximum, err := engine.EvaluateDiceFree(maxExpr, values, res)
		if err != nil {
			return nil, err
		}
		if minimum > maximum || maximum-minimum > rng.MaxSafeInteger {
			return nil, invalid(res)
		}
		initial := maximum
		if _, set := u.current[res]; !set {
			if definition := u.template.resources[res]; definition != nil && definition.initial != nil {
				if initial, err = engine.EvaluateDiceFree(definition.initial, values, res); err != nil {
					return nil, err
				}
			}
		}
		states[res] = ResourceState{Minimum: minimum, Maximum: maximum, Current: initial}
	}
	for _, res := range u.resources {
		state := states[res]
		current, set := u.current[res]
		if !set {
			current = state.Current
		}
		state.Current = max(state.Minimum, min(current, state.Maximum))
		u.current[res] = state.Current
		states[res] = state
	}
	return &UnitResolution{Stats: outcomes, Resources: states}, nil
}

// Variables returns the resolved stat values, by name.
func (u *Unit) Variables() (map[string]int64, error) {
	resolution, err := u.Resolve()
	if err != nil {
		return nil, err
	}
	values := make(map[string]int64, len(resolution.Stats))
	for name, outcome := range resolution.Stats {
		values[name] = outcome.Value
	}
	return values, nil
}

// ChangeResource adds amount (negative to spend) to a resource, clamped to
// its bounds. An unknown name is specerr.UnknownResource; otherwise the unit
// is resolved, then the change follows the engine (specerr.InvalidAmount,
// specerr.Overflow). Clamping done by resolution is kept if the change
// fails.
func (u *Unit) ChangeResource(name string, amount int64) (engine.ResourceChange, error) {
	return u.updateResource(name, func(r *engine.Resource) (engine.ResourceChange, error) { return r.Change(amount) })
}

// SetResource sets a resource's amount, clamped to its bounds. Errors are as
// for ChangeResource.
func (u *Unit) SetResource(name string, amount int64) (engine.ResourceChange, error) {
	return u.updateResource(name, func(r *engine.Resource) (engine.ResourceChange, error) { return r.Set(amount) })
}

func (u *Unit) updateResource(name string, update func(*engine.Resource) (engine.ResourceChange, error)) (engine.ResourceChange, error) {
	if !u.hasResource(name) {
		return engine.ResourceChange{}, &specerr.Error{Code: specerr.UnknownResource, Position: specerr.NoPosition, Subject: name}
	}
	resolution, err := u.Resolve()
	if err != nil {
		return engine.ResourceChange{}, err
	}
	state := resolution.Resources[name]
	resource, err := engine.NewResource(state.Minimum, state.Maximum, state.Current)
	if err != nil {
		return engine.ResourceChange{}, err
	}
	change, err := update(resource)
	if err != nil {
		return engine.ResourceChange{}, err
	}
	u.current[name] = change.After
	return change, nil
}

func (u *Unit) hasResource(name string) bool {
	i := sort.SearchStrings(u.resources, name)
	return i < len(u.resources) && u.resources[i] == name
}

// CheckCallOptions are the optional arguments of Unit.Check.
type CheckCallOptions struct {
	// TargetNumber is compared with the total, if not nil.
	TargetNumber *int64
	// Modifiers apply after the unit's own modifiers.
	Modifiers []*engine.Modifier
	// Variables replace resolved stats of the same name.
	Variables map[string]int64
	// Source is the random source; nil means a new rng.SystemRandom.
	Source rng.RandomSource
}

// Check makes the template's check called name through the unit's check
// pipeline.
// The unit's resolved stats are the check's variables, replaced by
// opts.Variables of the same name; the unit's effective modifiers (its own,
// then its active conditions') come before opts.Modifiers. A name with no check definition is specerr.UnknownCheck;
// errors from resolving the unit or the check are returned as they are.
func (u *Unit) Check(name string, opts CheckCallOptions) (*engine.CheckResult, error) {
	definition, ok := u.template.checks[name]
	if !ok {
		return nil, &specerr.Error{Code: specerr.UnknownCheck, Position: specerr.NoPosition, Subject: name}
	}
	variables, err := u.Variables()
	if err != nil {
		return nil, err
	}
	for key, value := range opts.Variables {
		variables[key] = value
	}
	modifiers := append(u.effectiveModifiers(), opts.Modifiers...)
	request, err := engine.NewCheckRequest(name, definition.roll.Text(), engine.CheckOptions{
		Tags:         definition.tags,
		TargetNumber: opts.TargetNumber,
		Comparator:   definition.comparator,
		Modifiers:    modifiers,
		Variables:    variables,
	})
	if err != nil {
		return nil, err
	}
	return u.pipelines.Check.Resolve(request, opts.Source)
}

// AddModifier adds a modifier after the existing ones. A nil modifier is an
// error.
func (u *Unit) AddModifier(m *engine.Modifier) error {
	if m == nil {
		return errors.New("units: AddModifier called with a nil modifier")
	}
	u.modifiers = append(u.modifiers, m)
	return nil
}

// RemoveModifier removes the first modifier with the given id and reports
// whether one was removed.
func (u *Unit) RemoveModifier(id string) bool {
	for i, m := range u.modifiers {
		if m.ID == id {
			u.modifiers = append(u.modifiers[:i:i], u.modifiers[i+1:]...)
			return true
		}
	}
	return false
}

// ToMap returns the unit's own data, as spec/units.md defines, without
// resolving: "id", "name", "tags", "stats" (the unit's own, normalized),
// "resources", "actions" (the unit's own, normalized), "modifiers" (each
// with all seven fields), and "conditions" (the unit's own). A resource
// appears if the unit has an entry for it or once its amount is known.
func (u *Unit) ToMap() map[string]any {
	resources := map[string]any{}
	for _, res := range u.resources {
		data := map[string]any{}
		entry := u.entries[res]
		if entry != nil {
			if entry.maximum != nil {
				data["maximum"] = entry.maximum.Text()
			}
			if entry.minimum != nil {
				data["minimum"] = entry.minimum.Text()
			}
		}
		current, set := u.current[res]
		if set {
			data["current"] = current
		}
		if entry != nil || set {
			resources[res] = data
		}
	}
	stats := make(map[string]any, len(u.own))
	for name, stat := range u.own {
		stats[name] = stat.ToMap()
	}
	modifiers := make([]any, len(u.modifiers))
	for i, m := range u.modifiers {
		modifiers[i] = m.ToMap()
	}
	return map[string]any{
		"id":         u.id,
		"name":       u.name,
		"tags":       u.Tags(),
		"stats":      stats,
		"resources":  resources,
		"actions":    actionMaps(u.actions),
		"modifiers":  modifiers,
		"conditions": u.Conditions(),
	}
}

// nameList converts a list of names, as []string or a decoded JSON array,
// keeping order and duplicates.
func nameList(v any) ([]string, bool) {
	if _, ok := tagSet(v); !ok {
		return nil, false
	}
	switch x := v.(type) {
	case []string:
		return append([]string{}, x...), true
	case []any:
		out := make([]string, len(x))
		for i, item := range x {
			out[i] = item.(string)
		}
		return out, true
	}
	return nil, false
}
