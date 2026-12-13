package engine

import (
	"errors"
	"sort"
	"strings"

	"github.com/StoneSongInn/stonesong-sdk/go/dice"
	"github.com/StoneSongInn/stonesong-sdk/go/rng"
	"github.com/StoneSongInn/stonesong-sdk/go/specerr"
)

// Stage is a stage of the check and damage resolution pipelines.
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
	// Tags are the resolution's tags: values of effective Tag modifiers
	// (added in modify) and names added by hooks, such as "critical_hit".
	Tags map[string]struct{}
	// Result is the check result (owned by finalize).
	Result *CheckResult
}

// Hook is a function run during one stage of a pipeline. A non-nil error
// stops resolution and is returned by Pipeline.Resolve.
type Hook func(*Resolution) error

func defaultBuild(*Resolution) error { return nil }

// selectForRoll is the shared modify step of checks and damage parts: it
// reports dice where they are not allowed, applies groups, adds the values of
// effective Tag modifiers to tags, and returns the effective and suppressed
// modifiers and the base expression text.
func selectForRoll(target Target, modifiers []*Modifier, roll string, tags map[string]struct{}) (effective, suppressed []*Modifier, base string, err error) {
	candidates := matching(modifiers, target, false)
	for _, m := range candidates {
		if m.Value != nil && !m.Operation.allowsDiceInChecks() {
			if err := requireNoDice(m.Value, m.ID); err != nil {
				return nil, nil, "", err
			}
		}
	}
	effective, suppressed = selectModifiers(candidates)
	base = roll
	chosen := false
	for _, m := range effective {
		switch {
		case m.Operation == Tag:
			tags[m.Text] = struct{}{}
		case m.Operation == Set && !chosen:
			base, chosen = m.Text, true
		}
	}
	return effective, suppressed, base, nil
}

// combinedExpression returns the base expression in parentheses, then
// " + (value)" for each effective add modifier.
func combinedExpression(base string, effective []*Modifier) string {
	var b strings.Builder
	b.WriteString("(" + base + ")")
	for _, m := range effective {
		if m.Operation == Add {
			b.WriteString(" + (" + m.Text + ")")
		}
	}
	return b.String()
}

// rollExpression parses and evaluates text, attaching subject to errors.
func rollExpression(text string, src rng.RandomSource, variables map[string]int64, subject string) (*dice.RollResult, error) {
	expr, err := dice.Parse(text)
	if err != nil {
		return nil, specerr.WithSubject(err, subject)
	}
	roll, err := expr.Evaluate(src, variables)
	if err != nil {
		return nil, specerr.WithSubject(err, subject)
	}
	return roll, nil
}

// applyAfterRoll applies the multiply through maximum phases to a rolled
// total.
func applyAfterRoll(total int64, effective []*Modifier, variables map[string]int64) (int64, error) {
	for _, m := range effective {
		if m.Value == nil || m.Operation.allowsDiceInChecks() {
			continue
		}
		amount, err := evaluateDiceFree(m.Value, variables, m.ID)
		if err != nil {
			return 0, err
		}
		if total, err = applyOperation(total, m, amount); err != nil {
			return 0, err
		}
	}
	return total, nil
}

func defaultModify(r *Resolution) error {
	request := r.Request
	var err error
	r.Effective, r.Suppressed, r.BaseExpression, err = selectForRoll(request.target(), request.Modifiers, request.Roll.Text(), r.Tags)
	return err
}

func defaultRoll(r *Resolution) error {
	r.Expression = combinedExpression(r.BaseExpression, r.Effective)
	roll, err := rollExpression(r.Expression, r.Source, r.Request.Variables, r.Request.Name)
	if err != nil {
		return err
	}
	r.Roll = roll
	r.Total = roll.Total
	return nil
}

func defaultEvaluate(r *Resolution) error {
	request := r.Request
	total, err := applyAfterRoll(r.Total, r.Effective, request.Variables)
	if err != nil {
		return err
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
	tags := sortedTags(r.Tags)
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

// StagedPipeline holds ordered hooks per stage for a resolution of type R.
// It is shared by the check and damage pipelines here and the intake
// pipeline of units. Within a stage, hooks run in ascending order; equal
// orders run in registration order. It is not safe for concurrent
// modification.
type StagedPipeline[S comparable, R any] struct {
	stages []S
	hooks  map[S][]stagedHook[R]
}

type stagedHook[R any] struct {
	order int
	hook  func(*R) error
}

// NewStagedPipeline returns a pipeline with the given stages, in the order
// they run, and no hooks.
func NewStagedPipeline[S comparable, R any](stages []S) *StagedPipeline[S, R] {
	return &StagedPipeline[S, R]{stages: append([]S{}, stages...), hooks: map[S][]stagedHook[R]{}}
}

// AddHook registers hook to run during stage, in ascending order; ties run in
// registration order. Hooks for a stage the pipeline does not have never
// run.
func (p *StagedPipeline[S, R]) AddHook(stage S, hook func(*R) error, order int) {
	entries := append(p.hooks[stage], stagedHook[R]{order: order, hook: hook})
	sort.SliceStable(entries, func(a, b int) bool { return entries[a].order < entries[b].order })
	p.hooks[stage] = entries
}

// Hooks returns the hooks of stage, in the order they run.
func (p *StagedPipeline[S, R]) Hooks(stage S) []func(*R) error {
	hooks := make([]func(*R) error, len(p.hooks[stage]))
	for i, entry := range p.hooks[stage] {
		hooks[i] = entry.hook
	}
	return hooks
}

// Run runs every hook of every stage on r, in order, stopping at the first
// error.
func (p *StagedPipeline[S, R]) Run(r *R) error {
	for _, stage := range p.stages {
		for _, entry := range p.hooks[stage] {
			if err := entry.hook(r); err != nil {
				return err
			}
		}
	}
	return nil
}

// Pipeline resolves checks through ordered stages of hooks. Each new
// pipeline holds the engine's default hook (order 0) for every stage. Hooks
// with a negative order run before it, positive after it, and equal orders
// run in registration order. A Pipeline is not safe for concurrent
// modification.
type Pipeline struct {
	staged *StagedPipeline[Stage, Resolution]
}

// NewPipeline returns a pipeline with the engine's default hooks.
func NewPipeline() *Pipeline {
	p := &Pipeline{staged: NewStagedPipeline[Stage, Resolution](Stages)}
	p.AddHook(Build, defaultBuild, 0)
	p.AddHook(Modify, defaultModify, 0)
	p.AddHook(Roll, defaultRoll, 0)
	p.AddHook(Evaluate, defaultEvaluate, 0)
	p.AddHook(Finalize, defaultFinalize, 0)
	return p
}

// AddHook registers hook to run during stage, in ascending order; ties run in
// registration order. Hooks for a stage not in Stages never run.
func (p *Pipeline) AddHook(stage Stage, hook Hook, order int) { p.staged.AddHook(stage, hook, order) }

// Hooks returns the hooks of stage, in the order they run.
func (p *Pipeline) Hooks(stage Stage) []Hook {
	hooks := p.staged.Hooks(stage)
	out := make([]Hook, len(hooks))
	for i, hook := range hooks {
		out[i] = hook
	}
	return out
}

// Resolve runs request through every stage and returns the check result. A
// nil src uses a new SystemRandom. The first error returned by a hook stops
// resolution and is returned.
func (p *Pipeline) Resolve(req *CheckRequest, src rng.RandomSource) (*CheckResult, error) {
	if src == nil {
		src = rng.NewSystemRandom()
	}
	r := &Resolution{Request: req, Source: src, Tags: map[string]struct{}{}}
	if err := p.staged.Run(r); err != nil {
		return nil, err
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

// sortedTags returns the members of tags in ascending order, never nil.
func sortedTags(tags map[string]struct{}) []string {
	out := make([]string, 0, len(tags))
	for tag := range tags {
		out = append(out, tag)
	}
	sort.Strings(out)
	return out
}
