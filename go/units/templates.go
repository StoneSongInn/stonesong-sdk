// Package units implements units (layer 3) of tabletopsdk: unit templates
// and the units made from them, as specified in spec/units.md.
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

	"github.com/ashahide/tabletopsdk/go/dice"
	"github.com/ashahide/tabletopsdk/go/engine"
	"github.com/ashahide/tabletopsdk/go/specerr"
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
// bounds that are dice-free formulas over the unit's stats.
type ResourceDefinition struct {
	name             string
	maximum, minimum *dice.Expression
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

// ToMap returns the definition's normalized form, {"maximum", "minimum"}.
func (d *ResourceDefinition) ToMap() map[string]any {
	return map[string]any{"maximum": d.maximum.Text(), "minimum": d.minimum.Text()}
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

// UnitTemplate holds default stats, resource definitions, and check
// definitions shared by units. It is immutable. Formulas may name stats that
// only units define; whether every variable exists is checked when a unit is
// resolved.
type UnitTemplate struct {
	stats     map[string]*engine.Stat
	resources map[string]*ResourceDefinition
	checks    map[string]*CheckDefinition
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

// NewUnitTemplate creates a template. Two stats, resources, or checks with
// the same name are specerr.InvalidDefinition with that name as subject.
func NewUnitTemplate(stats []*engine.Stat, resources []*ResourceDefinition, checks []*CheckDefinition) (*UnitTemplate, error) {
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
	return &UnitTemplate{stats: statMap, resources: resourceMap, checks: checkMap}, nil
}

var (
	templateFields = []string{"stats", "resources", "checks"}
	resourceFields = []string{"maximum", "minimum"}
	checkFields    = []string{"roll", "tags", "comparator"}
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
// in the order spec/units.md defines: stats, then resource definitions in
// name order, then check definitions in name order.
func UnitTemplateFromMap(m map[string]any) (*UnitTemplate, error) {
	if m == nil || !hasOnly(m, templateFields...) {
		return nil, invalid("")
	}
	stats, statsOK := sectionMap(m, "stats")
	resources, resourcesOK := sectionMap(m, "resources")
	checks, checksOK := sectionMap(m, "checks")
	if !statsOK || !resourcesOK || !checksOK {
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
		definition, err := NewResourceDefinition(name, maximum, minimum)
		if err != nil {
			return nil, err
		}
		resourceList = append(resourceList, definition)
	}

	checkList := make([]*CheckDefinition, 0, len(checks))
	for _, name := range sortedKeys(checks) {
		spec, ok := checks[name].(map[string]any)
		if !engine.IsName(name) || !ok || !hasOnly(spec, checkFields...) {
			return nil, invalid(name)
		}
		var tags any = []string{}
		if raw, present := spec["tags"]; present {
			tags = raw
		}
		var comparator any = engine.AtLeast
		if raw, present := spec["comparator"]; present {
			comparator = raw
		}
		definition, err := newCheckDefinition(name, spec["roll"], tags, comparator)
		if err != nil {
			return nil, err
		}
		checkList = append(checkList, definition)
	}
	return NewUnitTemplate(statList, resourceList, checkList)
}

// ToMap returns the template's normalized form: "stats", "resources", and
// "checks", each a map by name.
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
	return map[string]any{"stats": stats, "resources": resources, "checks": checks}
}

// Stats returns the default stats, in name order.
func (t *UnitTemplate) Stats() []*engine.Stat {
	out := make([]*engine.Stat, 0, len(t.stats))
	for _, name := range sortedKeys(t.stats) {
		out = append(out, t.stats[name])
	}
	return out
}

// Resources returns the resource definitions, in name order.
func (t *UnitTemplate) Resources() []*ResourceDefinition {
	out := make([]*ResourceDefinition, 0, len(t.resources))
	for _, name := range sortedKeys(t.resources) {
		out = append(out, t.resources[name])
	}
	return out
}

// Checks returns the check definitions, in name order.
func (t *UnitTemplate) Checks() []*CheckDefinition {
	out := make([]*CheckDefinition, 0, len(t.checks))
	for _, name := range sortedKeys(t.checks) {
		out = append(out, t.checks[name])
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
