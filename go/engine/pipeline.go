package engine

import (
	"errors"
	"sort"
	"strings"

	"github.com/ashahide/tabletopsdk/go/dice"
	"github.com/ashahide/tabletopsdk/go/rng"
	"github.com/ashahide/tabletopsdk/go/specerr"
)

// Stage is a stage of the check resolution pipeline.
type Stage string

// Pipeline stages, in the order they run. The string values are part of the
// cross-language contract.
const (
	Build    Stage = "build"
	Modify   Stage = "modify"
	Roll     Stage = "roll"
	Evaluate Stage = "evaluate"
	Finalize Stage = "finalize"
)

// Stages lists the pipeline stages in the order they run.
var Stages = []Stage{Build, Modify, Roll, Evaluate, Finalize}

// Resolution is the mutable state of one check passing through a pipeline.
// Each stage owns some fields (see spec/engine.md); hooks should change only
// what their stage owns. Hooks that roll dice must use Source.
type Resolution struct {
	// Request is the check being resolved (owned by build and modify).
	Request *CheckRequest
	// Source is the random source for all dice rolled during resolution.
	Source rng.RandomSource
	// Effective lists the modifiers that take effect, in application order
	// (owned by modify).
	Effective []*Modifier
	// Suppressed lists the suppressed modifiers, in listed order (owned by
	// modify).
	Suppressed []*Modifier
	// BaseExpression is the roll text or the winning set modifier's value
	// (owned by modify).
	BaseExpression string
	// Expression is the combined expression (owned by roll).
	Expression string
	// Roll is the result of evaluating Expression (owned by roll).
	Roll *dice.RollResult
	// Total is the check's total (owned by roll and evaluate).
	Total int64
	// Success is the comparison with the target number, or nil (owned by
	// evaluate).
	Success *bool
	// Margin is Total minus the target number, or nil (owned by evaluate).
	Margin *int64
	// Tags are names added by hooks, such as "critical".
	Tags map[string]struct{}
	// Result is the check result (owned by finalize).
	Result *CheckResult
}

// Hook is a function run during one stage of a pipeline. A non-nil error
// stops resolution and is returned by Pipeline.Resolve.
type Hook func(*Resolution) error

func defaultBuild(*Resolution) error { return nil }

func defaultModify(r *Resolution) error {
	request := r.Request
	candidates := matching(request.Modifiers, request.target())
	for _, m := range candidates {
		if !m.Operation.allowsDiceInChecks() {
			if err := requireNoDice(m.Value, m.ID); err != nil {
				return err
			}
		}
	}
	r.Effective, r.Suppressed = selectModifiers(candidates)
	r.BaseExpression = request.Roll.Text()
	for _, m := range r.Effective {
		if m.Operation == Set {
			r.BaseExpression = m.Value.Text()
			break
		}
	}
	return nil
}

func defaultRoll(r *Resolution) error {
	var b strings.Builder
	b.WriteString("(" + r.BaseExpression + ")")
	for _, m := range r.Effective {
		if m.Operation == Add {
			b.WriteString(" + (" + m.Value.Text() + ")")
		}
	}
	r.Expression = b.String()
	name := r.Request.Name
	expr, err := dice.Parse(r.Expression)
	if err != nil {
		return specerr.WithSubject(err, name)
	}
	roll, err := expr.Evaluate(r.Source, r.Request.Variables)
	if err != nil {
		return specerr.WithSubject(err, name)
	}
	r.Roll = roll
	r.Total = roll.Total
	return nil
}

func defaultEvaluate(r *Resolution) error {
	request := r.Request
	total := r.Total
	for _, m := range r.Effective {
		if m.Operation.allowsDiceInChecks() {
			continue
		}
		amount, err := evaluateDiceFree(m.Value, request.Variables, m.ID)
		if err != nil {
			return err
		}
		if total, err = applyOperation(total, m, amount); err != nil {
			return err
		}
	}
	r.Total = total
	if request.TargetNumber == nil {
		r.Success, r.Margin = nil, nil
		return nil
	}
	target := *request.TargetNumber
	if (target < 0 && total > rng.MaxSafeInteger+target) || (target > 0 && total < -rng.MaxSafeInteger+target) {
		return subjectError(specerr.Overflow, request.Name)
	}
	margin := total - target
	if !inSafeRange(margin) {
		return subjectError(specerr.Overflow, request.Name)
	}
	success := request.Comparator.Compare(total, target)
	r.Success, r.Margin = &success, &margin
	return nil
}

func defaultFinalize(r *Resolution) error {
	if r.Roll == nil {
		return errors.New("engine: the roll stage did not produce a roll")
	}
	tags := make([]string, 0, len(r.Tags))
	for tag := range r.Tags {
		tags = append(tags, tag)
	}
	sort.Strings(tags)
	request := r.Request
	r.Result = &CheckResult{
		Name:         request.Name,
		Expression:   r.Expression,
		Roll:         r.Roll,
		Total:        r.Total,
		TargetNumber: request.TargetNumber,
		Comparator:   request.Comparator,
		Success:      r.Success,
		Margin:       r.Margin,
		Applied:      ids(r.Effective),
		Suppressed:   ids(r.Suppressed),
		Tags:         tags,
	}
	return nil
}

type hookEntry struct {
	order int
	hook  Hook
}

// Pipeline resolves checks through ordered stages of hooks. Each new
// pipeline holds the engine's default hook (order 0) for every stage. Hooks
// with a negative order run before it, positive after it, and equal orders
// run in registration order. A Pipeline is not safe for concurrent
// modification.
type Pipeline struct {
	hooks map[Stage][]hookEntry
}

// NewPipeline returns a pipeline with the engine's default hooks.
func NewPipeline() *Pipeline {
	p := &Pipeline{hooks: map[Stage][]hookEntry{}}
	p.AddHook(Build, defaultBuild, 0)
	p.AddHook(Modify, defaultModify, 0)
	p.AddHook(Roll, defaultRoll, 0)
	p.AddHook(Evaluate, defaultEvaluate, 0)
	p.AddHook(Finalize, defaultFinalize, 0)
	return p
}

// AddHook registers hook to run during stage, in ascending order; ties run in
// registration order. Hooks for a stage not in Stages never run.
func (p *Pipeline) AddHook(stage Stage, hook Hook, order int) {
	entries := append(p.hooks[stage], hookEntry{order: order, hook: hook})
	sort.SliceStable(entries, func(a, b int) bool { return entries[a].order < entries[b].order })
	p.hooks[stage] = entries
}

// Hooks returns the hooks of stage, in the order they run.
func (p *Pipeline) Hooks(stage Stage) []Hook {
	hooks := make([]Hook, len(p.hooks[stage]))
	for i, entry := range p.hooks[stage] {
		hooks[i] = entry.hook
	}
	return hooks
}

// Resolve runs request through every stage and returns the check result. A
// nil src uses a new SystemRandom. The first error returned by a hook stops
// resolution and is returned.
func (p *Pipeline) Resolve(req *CheckRequest, src rng.RandomSource) (*CheckResult, error) {
	if src == nil {
		src = rng.NewSystemRandom()
	}
	r := &Resolution{Request: req, Source: src, Tags: map[string]struct{}{}}
	for _, stage := range Stages {
		for _, entry := range p.hooks[stage] {
			if err := entry.hook(r); err != nil {
				return nil, err
			}
		}
	}
	if r.Result == nil {
		return nil, errors.New("engine: the finalize stage did not produce a result")
	}
	return r.Result, nil
}

// ResolveCheck resolves req with the default pipeline. A nil src uses a new
// SystemRandom.
func ResolveCheck(req *CheckRequest, src rng.RandomSource) (*CheckResult, error) {
	return NewPipeline().Resolve(req, src)
}
