package engine

import (
	"github.com/ashahide/tabletopsdk/go/dice"
	"github.com/ashahide/tabletopsdk/go/specerr"
)

// Comparator says how a check's total is compared with its target number.
type Comparator string

// Comparators. The string values are part of the cross-language contract.
const (
	AtLeast     Comparator = "at_least"
	GreaterThan Comparator = "greater_than"
	AtMost      Comparator = "at_most"
	LessThan    Comparator = "less_than"
	Equal       Comparator = "equal"
)

// Valid reports whether c is one of the comparators above.
func (c Comparator) Valid() bool {
	switch c {
	case AtLeast, GreaterThan, AtMost, LessThan, Equal:
		return true
	}
	return false
}

// Compare reports whether total compares successfully with targetNumber.
func (c Comparator) Compare(total, targetNumber int64) bool {
	switch c {
	case AtLeast:
		return total >= targetNumber
	case GreaterThan:
		return total > targetNumber
	case AtMost:
		return total <= targetNumber
	case LessThan:
		return total < targetNumber
	default:
		return total == targetNumber
	}
}

// CheckRequest is a request to roll a check. Create one with NewCheckRequest
// or CheckRequestFromMap, which validate it. Its fields are exported so that
// build and modify hooks can adjust them; changes are not re-validated.
type CheckRequest struct {
	// Name is the check's name; modifiers may target it.
	Name string
	// Tags may be targeted by modifiers with "#tag".
	Tags []string
	// Roll is the base roll expression.
	Roll *dice.Expression
	// TargetNumber is compared with the total, if not nil.
	TargetNumber *int64
	// Comparator says how the total is compared with TargetNumber.
	Comparator Comparator
	// Modifiers are the candidate modifiers; those matching the check apply.
	Modifiers []*Modifier
	// Variables are the values of variables in Roll and modifier values.
	Variables map[string]int64
}

// CheckOptions are the optional fields of a check request.
type CheckOptions struct {
	// Tags may be targeted by modifiers with "#tag".
	Tags []string
	// TargetNumber is compared with the total, if not nil.
	TargetNumber *int64
	// Comparator says how the total is compared; "" means AtLeast.
	Comparator Comparator
	// Modifiers are the candidate modifiers.
	Modifiers []*Modifier
	// Variables are the values of variables in the roll and modifier values.
	Variables map[string]int64
}

// checkInput holds a check request's fields before validation, as raw
// decoded values. Its modifiers are already validated.
type checkInput struct {
	name         any
	roll         any
	tags         any
	targetNumber any
	comparator   any
	modifiers    []*Modifier
	variables    map[string]any
}

func (in checkInput) build() (*CheckRequest, error) {
	name, _ := in.name.(string)
	if !isName(name) {
		return nil, subjectError(specerr.InvalidDefinition, "")
	}
	invalid := subjectError(specerr.InvalidDefinition, name)
	tags, ok := nameList(in.tags)
	if !ok {
		return nil, invalid
	}
	rollText, ok := in.roll.(string)
	if !ok {
		return nil, invalid
	}
	var targetNumber *int64
	if in.targetNumber != nil {
		value, ok := safeInt(in.targetNumber)
		if !ok {
			return nil, invalid
		}
		targetNumber = &value
	}
	comparatorText, _ := in.comparator.(string)
	comparator := Comparator(comparatorText)
	if !comparator.Valid() {
		return nil, invalid
	}
	roll, err := parseExpression(rollText, name)
	if err != nil {
		return nil, err
	}
	variables := make(map[string]int64, len(in.variables))
	for key, raw := range in.variables {
		value, ok := safeInt(raw)
		if !ok {
			return nil, subjectError(specerr.InvalidVariable, name)
		}
		variables[key] = value
	}
	return &CheckRequest{
		Name:         name,
		Tags:         tags,
		Roll:         roll,
		TargetNumber: targetNumber,
		Comparator:   comparator,
		Modifiers:    append([]*Modifier{}, in.modifiers...),
		Variables:    variables,
	}, nil
}

// NewCheckRequest creates a validated check request. It fails with
// specerr.InvalidDefinition for an invalid name (no subject), or invalid
// tags, target number, or comparator (subject: name); with the parse error of
// roll; or with specerr.InvalidVariable for a variable outside the safe
// range.
func NewCheckRequest(name, roll string, opts CheckOptions) (*CheckRequest, error) {
	in := checkInput{
		name:       name,
		roll:       roll,
		tags:       append([]string{}, opts.Tags...),
		comparator: string(opts.Comparator),
		modifiers:  opts.Modifiers,
		variables:  make(map[string]any, len(opts.Variables)),
	}
	if opts.Comparator == "" {
		in.comparator = string(AtLeast)
	}
	if opts.TargetNumber != nil {
		in.targetNumber = *opts.TargetNumber
	}
	for key, value := range opts.Variables {
		in.variables[key] = value
	}
	return in.build()
}

var checkFields = []string{"name", "tags", "roll", "target_number", "comparator", "modifiers", "variables"}

// CheckRequestFromMap creates a check request from its serialized form, as
// decoded by encoding/json (preferably with Decoder.UseNumber). Modifiers are
// created with ModifierFromMap before the other fields are validated.
func CheckRequestFromMap(m map[string]any) (*CheckRequest, error) {
	name, _ := m["name"].(string)
	if !isName(name) {
		return nil, subjectError(specerr.InvalidDefinition, "")
	}
	invalid := subjectError(specerr.InvalidDefinition, name)
	if !hasOnly(m, checkFields...) {
		return nil, invalid
	}
	if _, ok := m["roll"]; !ok {
		return nil, invalid
	}
	variables := map[string]any{}
	if raw, present := m["variables"]; present {
		var ok bool
		if variables, ok = raw.(map[string]any); !ok {
			return nil, invalid
		}
	}
	var rawModifiers []map[string]any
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
			return nil, invalid
		}
	}
	modifiers := make([]*Modifier, 0, len(rawModifiers))
	for _, spec := range rawModifiers {
		modifier, err := ModifierFromMap(spec)
		if err != nil {
			return nil, err
		}
		modifiers = append(modifiers, modifier)
	}
	in := checkInput{
		name:         name,
		roll:         m["roll"],
		tags:         []string{},
		targetNumber: m["target_number"],
		comparator:   string(AtLeast),
		modifiers:    modifiers,
		variables:    variables,
	}
	if raw, present := m["tags"]; present {
		in.tags = raw
	}
	if raw, present := m["comparator"]; present {
		in.comparator = raw
	}
	return in.build()
}

func (r *CheckRequest) target() Target { return Target{Name: r.Name, Tags: r.Tags} }

// CheckResult is the outcome of a check. Its JSON encoding is the check
// result form defined in spec/engine.md.
type CheckResult struct {
	// Name is the check's name.
	Name string `json:"name"`
	// Expression is the combined expression that was rolled.
	Expression string `json:"expression"`
	// Roll is the result of evaluating Expression.
	Roll *dice.RollResult `json:"roll"`
	// Total is the roll's total after the remaining modifier phases.
	Total int64 `json:"total"`
	// TargetNumber is the request's target number, or nil.
	TargetNumber *int64 `json:"target_number"`
	// Comparator is the request's comparator.
	Comparator Comparator `json:"comparator"`
	// Success is the comparison of Total with TargetNumber, or nil.
	Success *bool `json:"success"`
	// Margin is Total - TargetNumber, or nil.
	Margin *int64 `json:"margin"`
	// Applied lists the ids of the modifiers applied, in application order.
	Applied []string `json:"applied"`
	// Suppressed lists the ids of the modifiers suppressed, in listed order.
	Suppressed []string `json:"suppressed"`
	// Tags are the names added by pipeline hooks, sorted.
	Tags []string `json:"tags"`
}
