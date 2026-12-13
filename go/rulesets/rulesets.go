// Package rulesets implements rulesets (layer 4) and overlays (layer 5) of
// stonesong-sdk: ruleset documents, composition, the registry, and
// configuration, as specified in spec/rulesets.md.
//
// A ruleset provides a unit template, ready-made units, and, optionally, an
// Installer that adds hooks to the unit pipelines. The rulesets bundled with the module are
// in DefaultRegistry.
//
//	ruleset, _ := rulesets.Load(&rulesets.Config{Ruleset: "core"})
//	unit, _ := ruleset.CreateUnit(map[string]any{
//		"id":    "box",
//		"stats": map[string]any{"weight": map[string]any{"base": 3}},
//	})
//	variables, _ := unit.Variables()
//	fmt.Println(variables) // map[weight:3]
//
// Errors are *specerr.Error values, as for the engine and units.
package rulesets

import (
	"regexp"

	"github.com/StoneSongInn/stonesong-sdk/go/engine"
	"github.com/StoneSongInn/stonesong-sdk/go/specerr"
	"github.com/StoneSongInn/stonesong-sdk/go/units"
)

// Installer adds a ruleset's hooks to a unit's check, damage, and intake
// pipelines.
type Installer func(*units.Pipelines)

var idPattern = regexp.MustCompile(`^[a-z][a-z0-9_]*$`)

// IsRulesetID reports whether s is a valid ruleset id: lowercase letters,
// digits, and "_", starting with a letter.
func IsRulesetID(s string) bool { return idPattern.MatchString(s) }

func subjectError(code specerr.Code, subject string) *specerr.Error {
	return &specerr.Error{Code: code, Position: specerr.NoPosition, Subject: subject}
}

var (
	templateFields = []string{"stats", "resources", "checks", "actions", "conditions", "damage"}
	documentFields = []string{"id", "name", "version", "license", "extends", "units",
		"stats", "resources", "checks", "actions", "conditions", "damage"}
)

// RulesetDefinition is a validated ruleset document plus its optional hook
// installer. It is immutable.
type RulesetDefinition struct {
	id, name, version, license string
	extends                    string
	template                   *units.UnitTemplate
	units                      map[string]map[string]any
	install                    Installer
}

// NewRulesetDefinition validates a ruleset document, as decoded by
// encoding/json (preferably with Decoder.UseNumber). A missing or ill-typed
// field, an invalid id, an unknown field, or a "units" key that is not a
// name or value that is not an object or has an "id" is
// specerr.InvalidDefinition with the ruleset's id as subject (none if the id
// is not a string); the template entries are then validated as a unit
// template (units.PartialUnitTemplateFromMap: the damage entry may name
// inherited resources, and condition includes inherited conditions), with
// their own subjects. Ready-made unit data is
// validated only when a unit is created from it. install may be nil.
func NewRulesetDefinition(document map[string]any, install Installer) (*RulesetDefinition, error) {
	id, _ := document["id"].(string)
	invalid := subjectError(specerr.InvalidDefinition, id)
	if document == nil || !IsRulesetID(id) {
		return nil, invalid
	}
	for key := range document {
		if !contains(documentFields, key) {
			return nil, invalid
		}
	}
	name, nameOK := document["name"].(string)
	version, versionOK := document["version"].(string)
	license, licenseOK := document["license"].(string)
	if !nameOK || !versionOK || !licenseOK {
		return nil, invalid
	}
	extends := ""
	if raw := document["extends"]; raw != nil {
		text, ok := raw.(string)
		if !ok || !IsRulesetID(text) {
			return nil, invalid
		}
		extends = text
	}
	readyMade := map[string]map[string]any{}
	if raw, present := document["units"]; present {
		list, ok := raw.(map[string]any)
		if !ok {
			return nil, invalid
		}
		for key, value := range list {
			data, ok := value.(map[string]any)
			if !engine.IsName(key) || !ok {
				return nil, invalid
			}
			if _, hasID := data["id"]; hasID {
				return nil, invalid
			}
			readyMade[key] = copyMap(data)
		}
	}
	entries := map[string]any{}
	for _, field := range templateFields {
		if raw, present := document[field]; present {
			entries[field] = raw
		}
	}
	template, err := units.PartialUnitTemplateFromMap(entries)
	if err != nil {
		return nil, err
	}
	return &RulesetDefinition{
		id: id, name: name, version: version, license: license,
		extends: extends, template: template, units: readyMade, install: install,
	}, nil
}

// copyMap returns a shallow copy of m.
func copyMap(m map[string]any) map[string]any {
	out := make(map[string]any, len(m))
	for key, value := range m {
		out[key] = value
	}
	return out
}

// copyUnits returns a copy of ready-made unit data, copying each unit's
// top-level map.
func copyUnits(m map[string]map[string]any) map[string]map[string]any {
	out := make(map[string]map[string]any, len(m))
	for key, data := range m {
		out[key] = copyMap(data)
	}
	return out
}

func contains(list []string, s string) bool {
	for _, x := range list {
		if x == s {
			return true
		}
	}
	return false
}

// ID returns the ruleset's id.
func (d *RulesetDefinition) ID() string { return d.id }

// Name returns the ruleset's display name.
func (d *RulesetDefinition) Name() string { return d.name }

// Version returns the ruleset's own version, for display.
func (d *RulesetDefinition) Version() string { return d.version }

// License returns the SPDX identifier of the content's license.
func (d *RulesetDefinition) License() string { return d.license }

// Extends returns the id of the ruleset this one builds on and true, or ""
// and false if none.
func (d *RulesetDefinition) Extends() (string, bool) { return d.extends, d.extends != "" }

// Template returns the ruleset's own unit template.
func (d *RulesetDefinition) Template() *units.UnitTemplate { return d.template }

// Install returns the ruleset's hook installer, or nil if it has none.
func (d *RulesetDefinition) Install() Installer { return d.install }

// Units returns a copy of the ready-made unit data, by name (not yet
// validated).
func (d *RulesetDefinition) Units() map[string]map[string]any { return copyUnits(d.units) }

// ToMap returns the document, with the template in normalized form,
// "extends" nil if none, and "units".
func (d *RulesetDefinition) ToMap() map[string]any {
	m := d.template.ToMap()
	m["units"] = d.unitsAny()
	m["id"], m["name"], m["version"], m["license"] = d.id, d.name, d.version, d.license
	m["extends"] = nil
	if d.extends != "" {
		m["extends"] = d.extends
	}
	return m
}

func (d *RulesetDefinition) unitsAny() map[string]any {
	out := make(map[string]any, len(d.units))
	for key, data := range d.units {
		out[key] = copyMap(data)
	}
	return out
}

// Ruleset is a composition of rulesets in use: its components, merged
// template, ready-made units, and hooks.
type Ruleset struct {
	components []string
	template   *units.UnitTemplate
	units      map[string]map[string]any
	installers []Installer
}

// newRuleset merges definitions in order: an entry or ready-made unit
// replaces any earlier one with the same name, whole, and the last damage
// entry wins. The merged template is then validated.
func newRuleset(definitions []*RulesetDefinition) (*Ruleset, error) {
	stats := map[string]*engine.Stat{}
	resources := map[string]*units.ResourceDefinition{}
	checks := map[string]*units.CheckDefinition{}
	actions := map[string]*units.ActionDefinition{}
	conditions := map[string]*units.ConditionDefinition{}
	var damage *units.DamageEntry
	r := &Ruleset{units: map[string]map[string]any{}}
	for _, d := range definitions {
		for _, stat := range d.template.Stats() {
			stats[stat.Name()] = stat
		}
		for _, resource := range d.template.Resources() {
			resources[resource.Name()] = resource
		}
		for _, check := range d.template.Checks() {
			checks[check.Name()] = check
		}
		for _, action := range d.template.Actions() {
			actions[action.Name()] = action
		}
		for _, condition := range d.template.Conditions() {
			conditions[condition.Name()] = condition
		}
		if entry := d.template.Damage(); entry != nil {
			damage = entry
		}
		for key, data := range d.units {
			r.units[key] = data
		}
		r.components = append(r.components, d.id)
		if d.install != nil {
			r.installers = append(r.installers, d.install)
		}
	}
	template, err := units.NewUnitTemplateWith(values(stats), values(resources), values(checks),
		units.TemplateOptions{Actions: values(actions), Conditions: values(conditions), Damage: damage})
	if err != nil {
		return nil, err
	}
	r.template = template
	return r, nil
}

func values[V any](m map[string]V) []V {
	out := make([]V, 0, len(m))
	for _, v := range m {
		out = append(out, v)
	}
	return out
}

// Components returns the component ruleset ids, in composition order.
func (r *Ruleset) Components() []string { return append([]string{}, r.components...) }

// Template returns the merged unit template.
func (r *Ruleset) Template() *units.UnitTemplate { return r.template }

// Units returns a copy of the ready-made unit data, by name.
func (r *Ruleset) Units() map[string]map[string]any { return copyUnits(r.units) }

// Pipelines returns new check, damage, and intake pipelines with every
// component's hooks installed, in composition order.
func (r *Ruleset) Pipelines() *units.Pipelines {
	pipelines := units.NewPipelines()
	for _, install := range r.installers {
		install(pipelines)
	}
	return pipelines
}

// CreateUnit creates a unit from its serialized form with the ruleset's
// template and new pipelines. Errors are those of units.UnitFromMap.
func (r *Ruleset) CreateUnit(data map[string]any) (*units.Unit, error) {
	return units.UnitFromMap(data, r.template, r.Pipelines())
}

// Unit creates a unit with the given id from the ready-made unit called
// name. No such unit is specerr.UnknownUnit (subject: name); otherwise errors
// are those of CreateUnit.
func (r *Ruleset) Unit(name, id string) (*units.Unit, error) {
	data, ok := r.units[name]
	if !ok {
		return nil, subjectError(specerr.UnknownUnit, name)
	}
	unit := copyMap(data)
	unit["id"] = id
	return r.CreateUnit(unit)
}

// Registry maps ruleset ids to definitions. It is mutable and not safe for
// concurrent modification. See DefaultRegistry for the bundled rulesets.
type Registry struct {
	ids         []string
	definitions map[string]*RulesetDefinition
}

// NewRegistry returns an empty registry.
func NewRegistry() *Registry {
	return &Registry{definitions: map[string]*RulesetDefinition{}}
}

// Register validates a document with NewRulesetDefinition and adds it.
// Registering an id twice is specerr.InvalidDefinition (subject: the id).
func (g *Registry) Register(document map[string]any, install Installer) (*RulesetDefinition, error) {
	definition, err := NewRulesetDefinition(document, install)
	if err != nil {
		return nil, err
	}
	if err := g.RegisterDefinition(definition); err != nil {
		return nil, err
	}
	return definition, nil
}

// RegisterDefinition adds a definition. Registering an id twice is
// specerr.InvalidDefinition (subject: the id).
func (g *Registry) RegisterDefinition(definition *RulesetDefinition) error {
	if _, dup := g.definitions[definition.id]; dup {
		return subjectError(specerr.InvalidDefinition, definition.id)
	}
	g.definitions[definition.id] = definition
	g.ids = append(g.ids, definition.id)
	return nil
}

// Get returns the definition with the given id, if registered.
func (g *Registry) Get(id string) (*RulesetDefinition, bool) {
	definition, ok := g.definitions[id]
	return definition, ok
}

// IDs returns the registered ids, in registration order.
func (g *Registry) IDs() []string { return append([]string{}, g.ids...) }

// Compose composes base with overlays: the base's ancestors (root first) and
// the base, then each overlay's ancestors and the overlay, skipping rulesets
// already included. An unregistered id is specerr.UnknownRuleset; a ruleset
// that reaches itself through extends is specerr.CircularDependency
// (subject: the first id reached twice).
func (g *Registry) Compose(base string, overlays ...string) (*Ruleset, error) {
	var order []*RulesetDefinition
	included := map[string]bool{}
	for _, start := range append([]string{base}, overlays...) {
		chain, err := g.chain(start)
		if err != nil {
			return nil, err
		}
		for _, definition := range chain {
			if !included[definition.id] {
				included[definition.id] = true
				order = append(order, definition)
			}
		}
	}
	return newRuleset(order)
}

// Load composes the ruleset a configuration selects.
func (g *Registry) Load(config Config) (*Ruleset, error) {
	return g.Compose(config.Ruleset, config.Overlays...)
}

// chain returns start's ancestors, root first, then start.
func (g *Registry) chain(start string) ([]*RulesetDefinition, error) {
	var seen []*RulesetDefinition
	visited := map[string]bool{}
	for current := start; current != ""; {
		definition, ok := g.definitions[current]
		if !ok {
			return nil, subjectError(specerr.UnknownRuleset, current)
		}
		if visited[current] {
			return nil, subjectError(specerr.CircularDependency, current)
		}
		visited[current] = true
		seen = append(seen, definition)
		current = definition.extends
	}
	for i, j := 0, len(seen)-1; i < j; i, j = i+1, j-1 {
		seen[i], seen[j] = seen[j], seen[i]
	}
	return seen, nil
}
