package engine

import (
	"math/bits"
	"sort"
	"strings"

	"github.com/ashahide/tabletopsdk/go/dice"
	"github.com/ashahide/tabletopsdk/go/rng"
	"github.com/ashahide/tabletopsdk/go/specerr"
)

// Operation is what a modifier does to a value.
type Operation string

// Modifier operations, listed in the order of their phases. The string values
// are part of the cross-language contract.
const (
	Set      Operation = "set"
	Add      Operation = "add"
	Multiply Operation = "multiply"
	Divide   Operation = "divide"
	Minimum  Operation = "minimum"
	Maximum  Operation = "maximum"
)

var phases = []Operation{Set, Add, Multiply, Divide, Minimum, Maximum}

// phase returns the zero-based phase of op, or -1 if op is unknown.
func (op Operation) phase() int {
	for i, p := range phases {
		if p == op {
			return i
		}
	}
	return -1
}

// allowsDiceInChecks reports whether a check modifier with this operation may
// contain dice.
func (op Operation) allowsDiceInChecks() bool { return op == Set || op == Add }

// Target is what a modifier can apply to: a stat or check, by name and tags.
type Target struct {
	// Name is the stat's or check's name.
	Name string
	// Tags are the stat's or check's tags.
	Tags []string
}

func (t Target) hasTag(tag string) bool {
	for _, x := range t.Tags {
		if x == tag {
			return true
		}
	}
	return false
}

// Modifier is a change to a value, and why. Create one with NewModifier or
// ModifierFromMap, which validate it.
type Modifier struct {
	// ID identifies the modifier in results.
	ID string
	// Target is a stat or check name, or a tag prefixed with "#".
	Target string
	// Source is what produced the modifier, for display.
	Source string
	// Operation is what the modifier does.
	Operation Operation
	// Value is evaluated with the variables of the value being modified.
	Value *dice.Expression
	// Priority breaks ties in groups and among set modifiers.
	Priority int64
	// Group names a set of modifiers that do not stack; "" means none.
	Group string
}

// ModifierOptions are the optional fields of a modifier.
type ModifierOptions struct {
	// Source is what produced the modifier, for display.
	Source string
	// Priority breaks ties in groups and among set modifiers.
	Priority int64
	// Group names a set of modifiers that do not stack; "" means none.
	Group string
}

// modifierInput holds a modifier's fields before validation. The ok flags
// are false for values of the wrong type.
type modifierInput struct {
	id                  string
	idOK                bool
	target              string
	targetOK            bool
	operation           string
	operationOK         bool
	value               string
	valueOK             bool
	source              string
	sourceOK            bool
	priority            int64
	priorityOK          bool
	group               string
	groupOK, groupIsSet bool
}

// build validates in, in the order spec/engine.md and the reference
// implementation use.
func (in modifierInput) build() (*Modifier, error) {
	subject := ""
	if in.idOK {
		subject = in.id
	}
	invalid := subjectError(specerr.InvalidModifier, subject)
	if !in.idOK || !isName(in.id) {
		return nil, invalid
	}
	if !in.targetOK || !isName(strings.TrimPrefix(in.target, "#")) {
		return nil, invalid
	}
	if !in.operationOK || Operation(in.operation).phase() < 0 {
		return nil, invalid
	}
	if !in.sourceOK || !in.priorityOK || !inSafeRange(in.priority) {
		return nil, invalid
	}
	if !in.groupOK || (in.groupIsSet && !isName(in.group)) {
		return nil, invalid
	}
	if !in.valueOK {
		return nil, invalid
	}
	expr, err := parseExpression(in.value, in.id)
	if err != nil {
		return nil, err
	}
	group := ""
	if in.groupIsSet {
		group = in.group
	}
	return &Modifier{
		ID:        in.id,
		Target:    in.target,
		Source:    in.source,
		Operation: Operation(in.operation),
		Value:     expr,
		Priority:  in.priority,
		Group:     group,
	}, nil
}

// NewModifier creates a validated modifier. value is expression text. It
// fails with specerr.InvalidModifier (subject: id) for an invalid id, target,
// operation, priority, or group, or with the parse error of value.
func NewModifier(id, target string, op Operation, value string, opts ModifierOptions) (*Modifier, error) {
	return modifierInput{
		id: id, idOK: true,
		target: target, targetOK: true,
		operation: string(op), operationOK: true,
		value: value, valueOK: true,
		source: opts.Source, sourceOK: true,
		priority: opts.Priority, priorityOK: true,
		group: opts.Group, groupOK: true, groupIsSet: opts.Group != "",
	}.build()
}

var modifierFields = []string{"id", "source", "target", "operation", "value", "priority", "group"}

// ModifierFromMap creates a modifier from its serialized form, as decoded by
// encoding/json (preferably with Decoder.UseNumber). Unknown fields, missing
// required fields, and values of the wrong type are specerr.InvalidModifier,
// with the id as subject if it is a string.
func ModifierFromMap(m map[string]any) (*Modifier, error) {
	in := modifierInput{}
	in.id, in.idOK = m["id"].(string)
	if !hasOnly(m, modifierFields...) {
		return nil, subjectError(specerr.InvalidModifier, in.id)
	}
	for _, key := range []string{"id", "target", "operation", "value"} {
		if _, ok := m[key]; !ok {
			return nil, subjectError(specerr.InvalidModifier, in.id)
		}
	}
	in.target, in.targetOK = m["target"].(string)
	in.operation, in.operationOK = m["operation"].(string)
	in.value, in.valueOK = m["value"].(string)
	in.source, in.sourceOK = "", true
	if raw, ok := m["source"]; ok {
		in.source, in.sourceOK = raw.(string)
	}
	in.priority, in.priorityOK = 0, true
	if raw, ok := m["priority"]; ok {
		in.priority, in.priorityOK = safeInt(raw)
	}
	in.groupOK = true
	if raw, ok := m["group"]; ok && raw != nil {
		in.group, in.groupOK = raw.(string)
		in.groupIsSet = true
	}
	return in.build()
}

// Matches reports whether the modifier applies to t.
func (m *Modifier) Matches(t Target) bool {
	if tag, ok := strings.CutPrefix(m.Target, "#"); ok {
		return t.hasTag(tag)
	}
	return m.Target == t.Name
}

// ModifierOutcome is a value after modifiers, with the ids of the modifiers
// applied (in application order) and suppressed (in listed order).
type ModifierOutcome struct {
	// Value is the modified value.
	Value int64 `json:"value"`
	// Applied lists the ids of the modifiers applied, in application order.
	Applied []string `json:"applied"`
	// Suppressed lists the ids of the modifiers suppressed, in listed order.
	Suppressed []string `json:"suppressed"`
}

func ids(modifiers []*Modifier) []string {
	out := make([]string, len(modifiers))
	for i, m := range modifiers {
		out[i] = m.ID
	}
	return out
}

func matching(modifiers []*Modifier, target Target) []*Modifier {
	out := []*Modifier{}
	for _, m := range modifiers {
		if m.Matches(target) {
			out = append(out, m)
		}
	}
	return out
}

// selectModifiers applies groups and set selection to matching modifiers. It
// returns the effective modifiers in application order and the suppressed
// ones in listed order.
func selectModifiers(modifiers []*Modifier) (effective, suppressed []*Modifier) {
	isSuppressed := make([]bool, len(modifiers))
	winner := func(indexes []int) int {
		best := indexes[0]
		for _, i := range indexes[1:] {
			if modifiers[i].Priority > modifiers[best].Priority {
				best = i
			}
		}
		return best
	}
	suppressOthers := func(indexes []int) {
		if len(indexes) == 0 {
			return
		}
		keep := winner(indexes)
		for _, i := range indexes {
			if i != keep {
				isSuppressed[i] = true
			}
		}
	}
	groups := map[string][]int{}
	var groupOrder []string
	for i, m := range modifiers {
		if m.Group == "" {
			continue
		}
		if _, seen := groups[m.Group]; !seen {
			groupOrder = append(groupOrder, m.Group)
		}
		groups[m.Group] = append(groups[m.Group], i)
	}
	for _, g := range groupOrder {
		suppressOthers(groups[g])
	}
	var sets []int
	for i, m := range modifiers {
		if m.Operation == Set && !isSuppressed[i] {
			sets = append(sets, i)
		}
	}
	suppressOthers(sets)
	var order []int
	suppressed = []*Modifier{}
	for i, m := range modifiers {
		if isSuppressed[i] {
			suppressed = append(suppressed, m)
		} else {
			order = append(order, i)
		}
	}
	sort.SliceStable(order, func(a, b int) bool {
		return modifiers[order[a]].Operation.phase() < modifiers[order[b]].Operation.phase()
	})
	effective = make([]*Modifier, len(order))
	for k, i := range order {
		effective[k] = modifiers[i]
	}
	return effective, suppressed
}

// applyOperation applies one non-set modifier whose value evaluated to
// amount. Overflow is detected without relying on int64 wraparound.
func applyOperation(value int64, m *Modifier, amount int64) (int64, error) {
	overflow := subjectError(specerr.Overflow, m.ID)
	var result int64
	switch m.Operation {
	case Add:
		if (amount > 0 && value > rng.MaxSafeInteger-amount) || (amount < 0 && value < -rng.MaxSafeInteger-amount) {
			return 0, overflow
		}
		result = value + amount
	case Multiply:
		if value != 0 && amount != 0 {
			hi, lo := bits.Mul64(magnitude(value), magnitude(amount))
			if hi != 0 || lo > rng.MaxSafeInteger {
				return 0, overflow
			}
		}
		result = value * amount
	case Divide:
		if amount <= 0 {
			return 0, subjectError(specerr.InvalidModifier, m.ID)
		}
		result = value / amount
		if value%amount != 0 && value < 0 {
			result--
		}
	case Minimum:
		result = max(value, amount)
	case Maximum:
		result = min(value, amount)
	default:
		panic("engine: applyOperation called with " + string(m.Operation))
	}
	if !inSafeRange(result) {
		return 0, overflow
	}
	return result, nil
}

// magnitude returns |x| as a uint64, correct even for math.MinInt64.
func magnitude(x int64) uint64 {
	if x < 0 {
		return uint64(-(x + 1)) + 1
	}
	return uint64(x)
}

// applyDiceFree applies effective modifiers in application order; set
// replaces the base.
func applyDiceFree(base int64, effective []*Modifier, variables map[string]int64) (int64, error) {
	value := base
	for _, m := range effective {
		amount, err := evaluateDiceFree(m.Value, variables, m.ID)
		if err != nil {
			return 0, err
		}
		if m.Operation == Set {
			value = amount
			continue
		}
		if value, err = applyOperation(value, m, amount); err != nil {
			return 0, err
		}
	}
	return value, nil
}

// ApplyModifiers applies the modifiers matching target to base, without
// dice. vars supplies the variables of the modifier values; nil means none.
// A matching modifier whose value contains dice is specerr.DiceNotAllowed.
func ApplyModifiers(target Target, base int64, mods []*Modifier, vars map[string]int64) (*ModifierOutcome, error) {
	candidates := matching(mods, target)
	for _, m := range candidates {
		if err := requireNoDice(m.Value, m.ID); err != nil {
			return nil, err
		}
	}
	effective, suppressed := selectModifiers(candidates)
	if vars == nil {
		vars = map[string]int64{}
	}
	value, err := applyDiceFree(base, effective, vars)
	if err != nil {
		return nil, err
	}
	return &ModifierOutcome{Value: value, Applied: ids(effective), Suppressed: ids(suppressed)}, nil
}
