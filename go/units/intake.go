package units

import (
	"github.com/StoneSongInn/stonesong-sdk/go/engine"
	"github.com/StoneSongInn/stonesong-sdk/go/rng"
	"github.com/StoneSongInn/stonesong-sdk/go/specerr"
)

// IntakeStage is a stage of the intake pipeline.
type IntakeStage string

// Intake pipeline stages, in the order they run. The string values are part
// of the cross-language contract.
const (
	Adjust IntakeStage = "adjust"
	Apply  IntakeStage = "apply"
)

// IntakeStages lists the intake pipeline stages in the order they run.
var IntakeStages = []IntakeStage{Adjust, Apply}

// DamageInstance is an amount of damage of one type, taken by a unit.
type DamageInstance struct {
	// Type is the damage type, a name without dots.
	Type string `json:"type"`
	// Amount is a non-negative safe integer.
	Amount int64 `json:"amount"`
}

// DamageInstancesFromAny converts decoded JSON, a list of exactly
// {"type", "amount"} objects, to damage instances. Anything else is
// specerr.InvalidAmount (no subject). Unit.TakeDamage validates the values.
func DamageInstancesFromAny(v any) ([]DamageInstance, error) {
	fail := specerr.New(specerr.InvalidAmount, specerr.NoPosition)
	list, ok := v.([]any)
	if !ok {
		return nil, fail
	}
	out := make([]DamageInstance, len(list))
	for i, item := range list {
		m, ok := item.(map[string]any)
		if !ok || len(m) != 2 {
			return nil, fail
		}
		kind, kindOK := m["type"].(string)
		amount, amountOK := engine.SafeInt(m["amount"])
		if !kindOK || !amountOK {
			return nil, fail
		}
		out[i] = DamageInstance{Type: kind, Amount: amount}
	}
	return out, nil
}

// InstanceResult is a damage instance and its amount after adjustment.
type InstanceResult struct {
	// Type is the damage type.
	Type string `json:"type"`
	// Amount is the amount taken, before adjustment.
	Amount int64 `json:"amount"`
	// Adjusted is the amount after the adjust stage.
	Adjusted int64 `json:"adjusted"`
}

// ResourceSpend is the change to one resource while taking damage. Its JSON
// encoding is {"resource", "before", "after", "requested", "applied"}.
type ResourceSpend struct {
	// Resource is the resource's name.
	Resource string `json:"resource"`
	engine.ResourceChange
}

// IntakeResult is the outcome of taking damage. Its JSON encoding is the
// intake result defined in spec/units.md.
type IntakeResult struct {
	// Instances are the instances taken, with adjusted amounts.
	Instances []InstanceResult `json:"instances"`
	// Total is the sum of the adjusted amounts.
	Total int64 `json:"total"`
	// Changes lists the resources spent from, in order.
	Changes []ResourceSpend `json:"changes"`
	// Tags are the names added by hooks, sorted.
	Tags []string `json:"tags"`
	// Checks are the check results hooks made, in order; never nil.
	Checks []*engine.CheckResult `json:"checks"`
}

// IntakeResolution is the mutable state of damage passing through a unit's
// intake pipeline. Resolution is the unit's resolution before the damage;
// Instances start with Adjusted equal to Amount. Adjust hooks change
// Instances[i].Adjusted; apply hooks read Total and Changes. Hooks may make
// checks through the unit's check pipeline with Rng and append the results
// to Checks; a hook that changes a resource after apply updates its entry
// in Changes.
type IntakeResolution struct {
	// Unit is the unit taking damage.
	Unit *Unit
	// Resolution is the unit's resolution before the damage.
	Resolution *UnitResolution
	// Instances are the instances, in order (owned by adjust).
	Instances []InstanceResult
	// Total is the sum of the adjusted amounts (owned by apply).
	Total int64
	// Changes lists the resources spent from (owned by apply).
	Changes []ResourceSpend
	// Tags are names added by hooks; they become the result's tags.
	Tags map[string]struct{}
	// RequestTags are the tags given to Unit.TakeDamage, sorted, without
	// duplicates.
	RequestTags []string
	// Rng is the random source for rolls hooks make.
	Rng rng.RandomSource
	// Checks are the check results hooks made, in order.
	Checks []*engine.CheckResult
}

// IntakeHook is a function run during one stage of an intake pipeline. A
// non-nil error stops resolution and is returned by Unit.TakeDamage.
type IntakeHook func(*IntakeResolution) error

// defaultAdjust applies the unit's effective modifiers matching damage_taken.<type>
// (tag damage_taken) to each instance, dice-free, then raises it to 0.
func defaultAdjust(r *IntakeResolution) error {
	variables := make(map[string]int64, len(r.Resolution.Stats))
	for name, outcome := range r.Resolution.Stats {
		variables[name] = outcome.Value
	}
	modifiers := r.Unit.effectiveModifiers()
	for i := range r.Instances {
		instance := &r.Instances[i]
		target := engine.Target{Name: "damage_taken." + instance.Type, Tags: []string{"damage_taken"}}
		outcome, err := engine.ApplyModifiers(target, instance.Adjusted, modifiers, variables)
		if err != nil {
			return err
		}
		instance.Adjusted = max(0, outcome.Value)
	}
	return nil
}

// defaultApply spends the adjusted total from each buffer in order, as much
// as it holds above its minimum, then the rest from the damage resource.
func defaultApply(r *IntakeResolution) error {
	unit := r.Unit
	var total int64
	for _, instance := range r.Instances {
		if total += instance.Adjusted; total < -rng.MaxSafeInteger || total > rng.MaxSafeInteger {
			return &specerr.Error{Code: specerr.Overflow, Position: specerr.NoPosition, Subject: unit.id}
		}
	}
	r.Total = total
	entry := unit.template.damage
	remaining := total
	for _, name := range append(append([]string{}, entry.Buffers...), entry.Resource) {
		if remaining == 0 {
			break
		}
		resolution, err := unit.Resolve()
		if err != nil {
			return err
		}
		state := resolution.Resources[name]
		take := remaining
		if name != entry.Resource {
			take = min(remaining, state.Current-state.Minimum)
		}
		if take == 0 {
			continue
		}
		change, err := unit.ChangeResource(name, -take)
		if err != nil {
			return err
		}
		r.Changes = append(r.Changes, ResourceSpend{Resource: name, ResourceChange: change})
		remaining -= take
	}
	return nil
}

// IntakePipeline applies damage to a unit: adjust (modifiers on damage
// taken), then apply (spend buffers, then the damage resource). Each new
// pipeline holds the default hook (order 0) for both stages; hooks follow
// the engine's rules.
type IntakePipeline struct {
	staged *engine.StagedPipeline[IntakeStage, IntakeResolution]
}

// NewIntakePipeline returns an intake pipeline with the default hooks.
func NewIntakePipeline() *IntakePipeline {
	p := &IntakePipeline{staged: engine.NewStagedPipeline[IntakeStage, IntakeResolution](IntakeStages)}
	p.AddHook(Adjust, defaultAdjust, 0)
	p.AddHook(Apply, defaultApply, 0)
	return p
}

// AddHook registers hook to run during stage, in ascending order; ties run in
// registration order. Hooks for a stage not in IntakeStages never run.
func (p *IntakePipeline) AddHook(stage IntakeStage, hook IntakeHook, order int) {
	p.staged.AddHook(stage, hook, order)
}

// Hooks returns the hooks of stage, in the order they run.
func (p *IntakePipeline) Hooks(stage IntakeStage) []IntakeHook {
	hooks := p.staged.Hooks(stage)
	out := make([]IntakeHook, len(hooks))
	for i, hook := range hooks {
		out[i] = hook
	}
	return out
}

// resolve runs instances through every stage for unit, whose template has a
// damage entry, and returns the intake result.
func (p *IntakePipeline) resolve(unit *Unit, resolution *UnitResolution, instances []DamageInstance, tags []string, source rng.RandomSource) (*IntakeResult, error) {
	r := &IntakeResolution{
		Unit:        unit,
		Resolution:  resolution,
		Instances:   make([]InstanceResult, len(instances)),
		Changes:     []ResourceSpend{},
		Tags:        map[string]struct{}{},
		RequestTags: tags,
		Rng:         source,
		Checks:      []*engine.CheckResult{},
	}
	for i, instance := range instances {
		r.Instances[i] = InstanceResult{Type: instance.Type, Amount: instance.Amount, Adjusted: instance.Amount}
	}
	if err := p.staged.Run(r); err != nil {
		return nil, err
	}
	return &IntakeResult{
		Instances: append([]InstanceResult{}, r.Instances...),
		Total:     r.Total,
		Changes:   append([]ResourceSpend{}, r.Changes...),
		Tags:      sortedKeys(r.Tags),
		Checks:    append([]*engine.CheckResult{}, r.Checks...),
	}, nil
}

// Pipelines are the check, damage, and intake pipelines a unit uses. See
// "Pipelines" in spec/units.md.
type Pipelines struct {
	// Check resolves the unit's checks and action checks.
	Check *engine.Pipeline
	// Damage resolves the damage the unit's actions deal.
	Damage *engine.DamagePipeline
	// Intake applies damage the unit takes.
	Intake *IntakePipeline
}

// NewPipelines returns pipelines holding only the default hooks.
func NewPipelines() *Pipelines {
	return &Pipelines{Check: engine.NewPipeline(), Damage: engine.NewDamagePipeline(), Intake: NewIntakePipeline()}
}
