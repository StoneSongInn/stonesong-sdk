package engine

import (
	"sort"

	"github.com/StoneSongInn/stonesong-sdk/go/dice"
	"github.com/StoneSongInn/stonesong-sdk/go/specerr"
)

// Stat is a named integer: either a fixed base or a dice-free formula whose
// variables are other stats. Create one with NewBaseStat or NewFormulaStat.
type Stat struct {
	name    string
	base    int64
	formula *dice.Expression
	tags    []string
}

// Name returns the stat's name.
func (s *Stat) Name() string { return s.name }

// Base returns the stat's base and true, or 0 and false for a formula stat.
func (s *Stat) Base() (int64, bool) { return s.base, s.formula == nil }

// Formula returns the stat's formula, or nil for a base stat.
func (s *Stat) Formula() *dice.Expression { return s.formula }

// Tags returns a copy of the stat's tags.
func (s *Stat) Tags() []string { return append([]string{}, s.tags...) }

// ToMap returns the stat's serialized form: {"base": n} or
// {"formula": text}, plus "tags" (sorted, without duplicates) only when the
// stat has tags.
func (s *Stat) ToMap() map[string]any {
	m := map[string]any{}
	if s.formula == nil {
		m["base"] = s.base
	} else {
		m["formula"] = s.formula.Text()
	}
	if tags := sortedSet(s.tags); len(tags) > 0 {
		m["tags"] = tags
	}
	return m
}

func (s *Stat) target() Target { return Target{Name: s.name, Tags: s.tags} }

// statInput holds a stat's fields before validation, as raw decoded values.
// A nil base or formula is absent.
type statInput struct {
	name    string
	base    any
	formula any
	tags    any
}

func (in statInput) build() (*Stat, error) {
	invalid := subjectError(specerr.InvalidDefinition, in.name)
	if !isName(in.name) || (in.base == nil) == (in.formula == nil) {
		return nil, invalid
	}
	tags, ok := nameList(in.tags)
	if !ok {
		return nil, invalid
	}
	stat := &Stat{name: in.name, tags: tags}
	if in.base != nil {
		base, ok := safeInt(in.base)
		if !ok {
			return nil, invalid
		}
		stat.base = base
		return stat, nil
	}
	text, ok := in.formula.(string)
	if !ok {
		return nil, invalid
	}
	expr, err := parseExpression(text, in.name)
	if err != nil {
		return nil, err
	}
	if err := requireNoDice(expr, in.name); err != nil {
		return nil, err
	}
	stat.formula = expr
	return stat, nil
}

// NewBaseStat creates a stat with a fixed base. It fails with
// specerr.InvalidDefinition (subject: name) for an invalid name or tag, or a
// base outside the safe range.
func NewBaseStat(name string, base int64, tags ...string) (*Stat, error) {
	return statInput{name: name, base: base, tags: append([]string{}, tags...)}.build()
}

// NewFormulaStat creates a stat computed from a dice-free formula. It fails
// with specerr.InvalidDefinition for an invalid name or tag, the parse error
// of formula, or specerr.DiceNotAllowed, each with the stat's name as
// subject.
func NewFormulaStat(name, formula string, tags ...string) (*Stat, error) {
	return statInput{name: name, formula: formula, tags: append([]string{}, tags...)}.build()
}

// StatBlock is a set of stats, resolved together with modifiers.
type StatBlock struct {
	names []string
	stats map[string]*Stat
}

// NewStatBlock creates a stat block. Two stats with the same name are
// specerr.InvalidDefinition with that name as subject.
func NewStatBlock(stats []*Stat) (*StatBlock, error) {
	block := &StatBlock{stats: map[string]*Stat{}}
	for _, stat := range stats {
		if _, dup := block.stats[stat.name]; dup {
			return nil, subjectError(specerr.InvalidDefinition, stat.name)
		}
		block.stats[stat.name] = stat
		block.names = append(block.names, stat.name)
	}
	sort.Strings(block.names)
	return block, nil
}

var statFields = []string{"base", "formula", "tags"}

// StatBlockFromMap creates a stat block from its serialized form,
// {"stats": {name: {"base" | "formula", "tags"}}}, as decoded by
// encoding/json (preferably with Decoder.UseNumber). Stats are validated in
// ascending name order.
func StatBlockFromMap(m map[string]any) (*StatBlock, error) {
	raw, ok := m["stats"].(map[string]any)
	if !ok || len(m) != 1 {
		return nil, subjectError(specerr.InvalidDefinition, "")
	}
	names := make([]string, 0, len(raw))
	for name := range raw {
		names = append(names, name)
	}
	sort.Strings(names)
	stats := make([]*Stat, 0, len(names))
	for _, name := range names {
		spec, ok := raw[name].(map[string]any)
		if !ok || !hasOnly(spec, statFields...) {
			return nil, subjectError(specerr.InvalidDefinition, name)
		}
		var tags any = []string{}
		if value, present := spec["tags"]; present {
			tags = value
		}
		stat, err := statInput{name: name, base: spec["base"], formula: spec["formula"], tags: tags}.build()
		if err != nil {
			return nil, err
		}
		stats = append(stats, stat)
	}
	return NewStatBlock(stats)
}

// Names returns the names of the block's stats, in name order.
func (b *StatBlock) Names() []string { return append([]string{}, b.names...) }

// Stat returns the stat with the given name, if any.
func (b *StatBlock) Stat(name string) (*Stat, bool) {
	stat, ok := b.stats[name]
	return stat, ok
}

// Resolve resolves every stat with the given modifiers, returning each
// stat's outcome by name. Errors are reported in the order spec/engine.md
// defines: dice in modifiers, cycles, then evaluation errors.
func (b *StatBlock) Resolve(mods []*Modifier) (map[string]*ModifierOutcome, error) {
	applicable := make(map[string][]*Modifier, len(b.names))
	for _, name := range b.names {
		applicable[name] = matching(mods, b.stats[name].target(), true)
	}
	for _, name := range b.names {
		for _, m := range applicable[name] {
			if err := requireNoDice(m.Value, m.ID); err != nil {
				return nil, err
			}
		}
	}

	dependencies := make(map[string][]string, len(b.names))
	for _, name := range b.names {
		used := map[string]struct{}{}
		if formula := b.stats[name].formula; formula != nil {
			for _, v := range formula.Variables() {
				used[v] = struct{}{}
			}
		}
		for _, m := range applicable[name] {
			for _, v := range m.Value.Variables() {
				used[v] = struct{}{}
			}
		}
		deps := []string{}
		for v := range used {
			if _, ok := b.stats[v]; ok {
				deps = append(deps, v)
			}
		}
		sort.Strings(deps)
		dependencies[name] = deps
	}
	for _, name := range b.names {
		if reaches(name, dependencies) {
			return nil, subjectError(specerr.CircularDependency, name)
		}
	}

	results := make(map[string]*ModifierOutcome, len(b.names))
	var resolve func(name string) error
	resolve = func(name string) error {
		if _, done := results[name]; done {
			return nil
		}
		variables := make(map[string]int64, len(dependencies[name]))
		for _, dep := range dependencies[name] {
			if err := resolve(dep); err != nil {
				return err
			}
			variables[dep] = results[dep].Value
		}
		stat := b.stats[name]
		base := stat.base
		if stat.formula != nil {
			var err error
			if base, err = evaluateDiceFree(stat.formula, variables, name); err != nil {
				return err
			}
		}
		effective, suppressed := selectModifiers(applicable[name])
		value, err := applyDiceFree(base, effective, variables)
		if err != nil {
			return err
		}
		results[name] = &ModifierOutcome{Value: value, Applied: ids(effective), Suppressed: ids(suppressed)}
		return nil
	}
	for _, name := range b.names {
		if err := resolve(name); err != nil {
			return nil, err
		}
	}
	return results, nil
}

// reaches reports whether start depends, directly or indirectly, on itself.
func reaches(start string, dependencies map[string][]string) bool {
	seen := map[string]bool{}
	pending := append([]string{}, dependencies[start]...)
	for len(pending) > 0 {
		name := pending[len(pending)-1]
		pending = pending[:len(pending)-1]
		if name == start {
			return true
		}
		if !seen[name] {
			seen[name] = true
			pending = append(pending, dependencies[name]...)
		}
	}
	return false
}
