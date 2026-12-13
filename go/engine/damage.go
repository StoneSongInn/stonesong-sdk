package engine

import (
	"errors"
	"strings"

	"github.com/StoneSongInn/stonesong-sdk/go/dice"
	"github.com/StoneSongInn/stonesong-sdk/go/rng"
	"github.com/StoneSongInn/stonesong-sdk/go/specerr"
)

// DamagePart is one typed part of a damage roll: a damage type (a name
// without dots), roll expression text, and optional tags.
type DamagePart struct {
	// Type is the damage type, such as "fire"; modifiers target it as
	// "damage.<type>".
	Type string
	// Roll is expression text.
	Roll string
	// Tags may be targeted by modifiers with "#tag".
	Tags []string
}

// DamageRequest is a request to roll damage. Create one with
// NewDamageRequest or DamageRequestFromMap, which validate it. Its fields
// are exported so that build and modify hooks can adjust them; changes are
// not re-validated.
type DamageRequest struct {
	// Name is the damage roll's name, for display and error subjects.
	Name string
	// Tags are read by hooks and matched by modifiers, with each part's tags.
	Tags []string
	// Parts are the typed parts, with sorted tags without duplicates.
	Parts []DamagePart
	// Rolls are the parsed rolls of Parts, by index.
	Rolls []*dice.Expression
	// Modifiers are the candidate modifiers.
	Modifiers []*Modifier
	// Variables are the values of variables in rolls and modifier values.
	Variables map[string]int64
}

// DamageOptions are the optional fields of a damage request.
type DamageOptions struct {
	// Tags are read by hooks (for example "critical_hit").
	Tags []string
	// Modifiers are the candidate modifiers.
	Modifiers []*Modifier
	// Variables are the values of variables in rolls and modifier values.
	Variables map[string]int64
}

// damageInput holds a damage request's fields before validation, as raw
// decoded values. Its modifiers are already validated.
type damageInput struct {
	name      string
	tags      any
	parts     []any
	modifiers []*Modifier
	variables map[string]any
}

var damagePartFields = []string{"type", "roll", "tags"}

// IsDamageType reports whether s is a valid damage type: a name without
// dots.
func IsDamageType(s string) bool { return isName(s) && !strings.Contains(s, ".") }

func (in damageInput) build() (*DamageRequest, error) {
	if !isName(in.name) {
		return nil, subjectError(specerr.InvalidDefinition, "")
	}
	invalid := subjectError(specerr.InvalidDefinition, in.name)
	tags, ok := nameList(in.tags)
	if !ok || len(in.parts) == 0 {
		return nil, invalid
	}
	parts := make([]DamagePart, len(in.parts))
	for i, raw := range in.parts {
		var kind, roll string
		var partTags any
		switch part := raw.(type) {
		case DamagePart:
			kind, roll, partTags = part.Type, part.Roll, append([]string{}, part.Tags...)
		case map[string]any:
			if !hasOnly(part, damagePartFields...) {
				return nil, invalid
			}
			var kindOK, rollOK bool
			kind, kindOK = part["type"].(string)
			roll, rollOK = part["roll"].(string)
			if !kindOK || !rollOK {
				return nil, invalid
			}
			partTags = []string{}
			if value, present := part["tags"]; present {
				partTags = value
			}
		default:
			return nil, invalid
		}
		names, ok := nameList(partTags)
		if !IsDamageType(kind) || !ok {
			return nil, invalid
		}
		parts[i] = DamagePart{Type: kind, Roll: roll, Tags: sortedSet(names)}
	}
	rolls := make([]*dice.Expression, len(parts))
	for i, part := range parts {
		expr, err := parseExpression(part.Roll, in.name)
		if err != nil {
			return nil, err
		}
		rolls[i] = expr
	}
	variables := make(map[string]int64, len(in.variables))
	for key, raw := range in.variables {
		value, ok := safeInt(raw)
		if !ok {
			return nil, subjectError(specerr.InvalidVariable, in.name)
		}
		variables[key] = value
	}
	return &DamageRequest{
		Name:      in.name,
		Tags:      sortedSet(tags),
		Parts:     parts,
		Rolls:     rolls,
		Modifiers: append([]*Modifier{}, in.modifiers...),
		Variables: variables,
	}, nil
}

// NewDamageRequest creates a validated damage request. It fails with
// specerr.InvalidDefinition for an invalid name (no subject), or invalid
// tags, no parts, or a part with an invalid type or tags (subject: name);
// with the parse error of a part's roll (subject: name); or with
// specerr.InvalidVariable for a variable outside the safe range.
func NewDamageRequest(name string, parts []DamagePart, opts DamageOptions) (*DamageRequest, error) {
	in := damageInput{
		name:      name,
		tags:      append([]string{}, opts.Tags...),
		parts:     make([]any, len(parts)),
		modifiers: opts.Modifiers,
		variables: make(map[string]any, len(opts.Variables)),
	}
	for i, part := range parts {
		in.parts[i] = part
	}
	for key, value := range opts.Variables {
		in.variables[key] = value
	}
	return in.build()
}

var damageFields = []string{"name", "tags", "parts", "modifiers", "variables"}

// DamageRequestFromMap creates a damage request from its serialized form,
// as decoded by encoding/json (preferably with Decoder.UseNumber). Modifiers
// are created with ModifierFromMap before the other fields are validated.
func DamageRequestFromMap(m map[string]any) (*DamageRequest, error) {
	name, _ := m["name"].(string)
	if !isName(name) {
		return nil, subjectError(specerr.InvalidDefinition, "")
	}
	invalid := subjectError(specerr.InvalidDefinition, name)
	if !hasOnly(m, damageFields...) {
		return nil, invalid
	}
	variables := map[string]any{}
	if raw, present := m["variables"]; present {
		var ok bool
		if variables, ok = raw.(map[string]any); !ok {
			return nil, invalid
		}
	}
	rawModifiers, ok := mapList(m, "modifiers")
	if !ok {
		return nil, invalid
	}
	parts, ok := m["parts"].([]any)
	if !ok {
		return nil, invalid
	}
	modifiers := make([]*Modifier, 0, len(rawModifiers))
	for _, spec := range rawModifiers {
		modifier, err := ModifierFromMap(spec)
		if err != nil {
			return nil, err
		}
		modifiers = append(modifiers, modifier)
	}
	in := damageInput{name: name, tags: []string{}, parts: parts, modifiers: modifiers, variables: variables}
	if raw, present := m["tags"]; present {
		in.tags = raw
	}
	return in.build()
}

// mapList returns m[key] as a list of maps; absent is an empty list. Items
// that are not maps become nil maps, which fail later validation.
func mapList(m map[string]any, key string) ([]map[string]any, bool) {
	raw, present := m[key]
	if !present {
		return nil, true
	}
	switch list := raw.(type) {
	case []map[string]any:
		return list, true
	case []any:
		out := make([]map[string]any, 0, len(list))
		for _, item := range list {
			spec, _ := item.(map[string]any)
			out = append(out, spec)
		}
		return out, true
	}
	return nil, false
}

// PartResolution is the mutable state of one damage part in a damage
// resolution. Expression is the combined expression, built in modify; hooks
// there may replace it (for example with dice.Expression.ScaleDice).
type PartResolution struct {
	// Part is the request's part.
	Part DamagePart
	// Effective lists the modifiers that take effect, in application order.
	Effective []*Modifier
	// Suppressed lists the suppressed modifiers, in listed order.
	Suppressed []*Modifier
	// BaseExpression is the part's roll or the winning set modifier's value.
	BaseExpression string
	// Expression is the combined expression that is rolled.
	Expression string
	// Roll is the result of evaluating Expression (owned by roll).
	Roll *dice.RollResult
	// Amount is the part's amount (owned by roll and evaluate).
	Amount int64
}

// DamagePartResult is the outcome of one damage part. Its JSON encoding is
// the part form of the damage result in spec/engine.md.
type DamagePartResult struct {
	// Type is the damage type.
	Type string `json:"type"`
	// Expression is the combined expression that was rolled.
	Expression string `json:"expression"`
	// Roll is the result of evaluating Expression.
	Roll *dice.RollResult `json:"roll"`
	// Amount is the part's damage, at least 0.
	Amount int64 `json:"amount"`
	// Applied lists the ids of the modifiers applied, in application order.
	Applied []string `json:"applied"`
	// Suppressed lists the ids of the modifiers suppressed, in listed order.
	Suppressed []string `json:"suppressed"`
}

// DamageResult is the outcome of a damage roll. Its JSON encoding is the
// damage result form defined in spec/engine.md.
type DamageResult struct {
	// Name is the damage roll's name.
	Name string `json:"name"`
	// Parts are the outcomes of the parts, in order.
	Parts []DamagePartResult `json:"parts"`
	// Total is the sum of the parts' amounts.
	Total int64 `json:"total"`
	// Tags are the request's tags and those added during resolution, sorted.
	Tags []string `json:"tags"`
}

// DamageResolution is the mutable state of one damage roll passing through
// a damage pipeline. Tags start as the request's tags. Hooks that roll dice
// must use Source.
type DamageResolution struct {
	// Request is the damage roll being resolved (owned by build and modify).
	Request *DamageRequest
	// Source is the random source for all dice rolled during resolution.
	Source rng.RandomSource
	// Parts holds one resolution per request part (built in modify).
	Parts []*PartResolution
	// Tags are the resolution's tags.
	Tags map[string]struct{}
	// Total is the sum of the amounts (owned by evaluate).
	Total int64
	// Result is the damage result (owned by finalize).
	Result *DamageResult
}

// DamageHook is a function run during one stage of a damage pipeline. A
// non-nil error stops resolution and is returned by DamagePipeline.Resolve.
type DamageHook func(*DamageResolution) error

func defaultDamageBuild(*DamageResolution) error { return nil }

func defaultDamageModify(r *DamageResolution) error {
	request := r.Request
	r.Parts = make([]*PartResolution, 0, len(request.Parts))
	for _, part := range request.Parts {
		state := &PartResolution{Part: part}
		target := Target{Name: "damage." + part.Type, Tags: append(append([]string{}, request.Tags...), part.Tags...)}
		var err error
		state.Effective, state.Suppressed, state.BaseExpression, err = selectForRoll(target, request.Modifiers, part.Roll, r.Tags)
		if err != nil {
			return err
		}
		state.Expression = combinedExpression(state.BaseExpression, state.Effective)
		r.Parts = append(r.Parts, state)
	}
	return nil
}

func defaultDamageRoll(r *DamageResolution) error {
	request := r.Request
	for _, state := range r.Parts {
		roll, err := rollExpression(state.Expression, r.Source, request.Variables, request.Name)
		if err != nil {
			return err
		}
		state.Roll = roll
		state.Amount = roll.Total
	}
	return nil
}

func defaultDamageEvaluate(r *DamageResolution) error {
	request := r.Request
	var total int64
	for _, state := range r.Parts {
		amount, err := applyAfterRoll(state.Amount, state.Effective, request.Variables)
		if err != nil {
			return err
		}
		state.Amount = max(0, amount)
	}
	for _, state := range r.Parts {
		if total += state.Amount; !inSafeRange(total) { // amounts are safe and not negative
			return subjectError(specerr.Overflow, request.Name)
		}
	}
	r.Total = total
	return nil
}

func defaultDamageFinalize(r *DamageResolution) error {
	parts := make([]DamagePartResult, len(r.Parts))
	for i, state := range r.Parts {
		if state.Roll == nil {
			return errors.New("engine: the roll stage did not roll every part")
		}
		parts[i] = DamagePartResult{
			Type:       state.Part.Type,
			Expression: state.Expression,
			Roll:       state.Roll,
			Amount:     state.Amount,
			Applied:    ids(state.Effective),
			Suppressed: ids(state.Suppressed),
		}
	}
	r.Result = &DamageResult{Name: r.Request.Name, Parts: parts, Total: r.Total, Tags: sortedTags(r.Tags)}
	return nil
}

// DamagePipeline resolves damage rolls through the same stages and hook
// rules as checks (see Pipeline). Each new pipeline holds the engine's
// default damage hook (order 0) for every stage.
type DamagePipeline struct {
	staged *StagedPipeline[Stage, DamageResolution]
}

// NewDamagePipeline returns a damage pipeline with the engine's default
// hooks.
func NewDamagePipeline() *DamagePipeline {
	p := &DamagePipeline{staged: NewStagedPipeline[Stage, DamageResolution](Stages)}
	p.AddHook(Build, defaultDamageBuild, 0)
	p.AddHook(Modify, defaultDamageModify, 0)
	p.AddHook(Roll, defaultDamageRoll, 0)
	p.AddHook(Evaluate, defaultDamageEvaluate, 0)
	p.AddHook(Finalize, defaultDamageFinalize, 0)
	return p
}

// AddHook registers hook to run during stage, in ascending order; ties run in
// registration order. Hooks for a stage not in Stages never run.
func (p *DamagePipeline) AddHook(stage Stage, hook DamageHook, order int) {
	p.staged.AddHook(stage, hook, order)
}

// Hooks returns the hooks of stage, in the order they run.
func (p *DamagePipeline) Hooks(stage Stage) []DamageHook {
	hooks := p.staged.Hooks(stage)
	out := make([]DamageHook, len(hooks))
	for i, hook := range hooks {
		out[i] = hook
	}
	return out
}

// Resolve runs request through every stage and returns the damage result. A
// nil src uses a new SystemRandom. The first error returned by a hook stops
// resolution and is returned.
func (p *DamagePipeline) Resolve(req *DamageRequest, src rng.RandomSource) (*DamageResult, error) {
	if src == nil {
		src = rng.NewSystemRandom()
	}
	tags := make(map[string]struct{}, len(req.Tags))
	for _, tag := range req.Tags {
		tags[tag] = struct{}{}
	}
	r := &DamageResolution{Request: req, Source: src, Tags: tags}
	if err := p.staged.Run(r); err != nil {
		return nil, err
	}
	if r.Result == nil {
		return nil, errors.New("engine: the finalize stage did not produce a result")
	}
	return r.Result, nil
}

// ResolveDamage resolves req with the default damage pipeline. A nil src
// uses a new SystemRandom.
func ResolveDamage(req *DamageRequest, src rng.RandomSource) (*DamageResult, error) {
	return NewDamagePipeline().Resolve(req, src)
}
