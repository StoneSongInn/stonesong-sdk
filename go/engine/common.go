// Package engine implements the engine (layer 2) of stonesong-sdk: modifiers,
// stats, resources, checks, damage, and their resolution pipelines, as
// specified in spec/engine.md.
//
// Like the layers below it, the engine knows nothing about any particular
// game. Rulesets supply names, formulas, and rules, and plug behavior into
// the check Pipeline and the DamagePipeline with hooks.
//
//	bless, _ := engine.NewModifier("bless", engine.Tagged("attack"), engine.Add, "1d4", engine.ModifierOptions{})
//	target := int64(15)
//	request, _ := engine.NewCheckRequest("attack", "1d20 + 3", engine.CheckOptions{
//		Tags:         []string{"attack"},
//		TargetNumber: &target,
//		Modifiers:    []*engine.Modifier{bless},
//	})
//	result, _ := engine.ResolveCheck(request, rng.NewXoshiro128StarStar(42))
//	fmt.Println(result.Expression, result.Total, *result.Success) // (1d20 + 3) + (1d4) 19 true
//
// Errors are *specerr.Error values; engine errors carry a Subject naming the
// stat, check, or modifier involved.
package engine

import (
	"encoding/json"
	"math"
	"regexp"
	"sort"
	"strconv"

	"github.com/StoneSongInn/stonesong-sdk/go/dice"
	"github.com/StoneSongInn/stonesong-sdk/go/rng"
	"github.com/StoneSongInn/stonesong-sdk/go/specerr"
)

var namePattern = regexp.MustCompile(`^[a-z_][a-z0-9_]*(?:\.[a-z_][a-z0-9_]*)*$`)

// isName reports whether s is a valid name (the expression IDENTIFIER rule).
func isName(s string) bool { return namePattern.MatchString(s) }

// IsName reports whether s is a valid name: the expression IDENTIFIER rule,
// such as "ability.dex" or "hit_points". Stats, checks, resources, tags, and
// modifier ids are names.
func IsName(s string) bool { return isName(s) }

// isNameValue reports whether v is a string that is a valid name.
func isNameValue(v any) bool {
	s, ok := v.(string)
	return ok && isName(s)
}

// inSafeRange reports whether v is within [-(2^53 - 1), 2^53 - 1].
func inSafeRange(v int64) bool { return v >= -rng.MaxSafeInteger && v <= rng.MaxSafeInteger }

// safeInt converts a decoded JSON value to a safe integer. It accepts
// json.Number, int, int64, and integral float64 values within the safe range,
// and rejects everything else, including booleans.
func safeInt(v any) (int64, bool) {
	var n int64
	switch x := v.(type) {
	case json.Number:
		parsed, err := strconv.ParseInt(string(x), 10, 64)
		if err != nil {
			return 0, false
		}
		n = parsed
	case int:
		n = int64(x)
	case int64:
		n = x
	case float64:
		if x != math.Trunc(x) || math.Abs(x) > rng.MaxSafeInteger {
			return 0, false
		}
		n = int64(x)
	default:
		return 0, false
	}
	return n, inSafeRange(n)
}

// SafeInt converts a value decoded by encoding/json to a safe integer, in
// [-(2^53 - 1), 2^53 - 1]. It accepts json.Number (as produced by
// Decoder.UseNumber), int, int64, and integral float64 values, and rejects
// everything else, including booleans and nil.
func SafeInt(v any) (int64, bool) { return safeInt(v) }

// nameList converts a decoded JSON value to a list of names.
func nameList(v any) ([]string, bool) {
	switch x := v.(type) {
	case []string:
		for _, s := range x {
			if !isName(s) {
				return nil, false
			}
		}
		return append([]string{}, x...), true
	case []any:
		names := make([]string, 0, len(x))
		for _, item := range x {
			s, ok := item.(string)
			if !ok || !isName(s) {
				return nil, false
			}
			names = append(names, s)
		}
		return names, true
	}
	return nil, false
}

// sortedSet returns the distinct values of names in ascending order, never
// nil.
func sortedSet(names []string) []string {
	out := []string{}
	for _, name := range names {
		if i := sort.SearchStrings(out, name); i == len(out) || out[i] != name {
			out = append(out, "")
			copy(out[i+1:], out[i:])
			out[i] = name
		}
	}
	return out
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

// subjectError returns an *specerr.Error with no position.
func subjectError(code specerr.Code, subject string) *specerr.Error {
	return &specerr.Error{Code: code, Position: specerr.NoPosition, Subject: subject}
}

// parseExpression parses text, attaching subject to parse errors.
func parseExpression(text, subject string) (*dice.Expression, error) {
	expr, err := dice.Parse(text)
	if err != nil {
		return nil, specerr.WithSubject(err, subject)
	}
	return expr, nil
}

// requireNoDice returns dice_not_allowed at the first dice term, if any.
func requireNoDice(expr *dice.Expression, subject string) error {
	if nodes := expr.DiceNodes(); len(nodes) > 0 {
		return &specerr.Error{Code: specerr.DiceNotAllowed, Position: nodes[0].Pos, Subject: subject}
	}
	return nil
}

// noDice is a random source for expressions already known to contain no
// dice. It never produces a value.
type noDice struct{}

func (noDice) NextUint32() uint32 { return 0 }

func (noDice) IntBetween(int64, int64) (int64, error) {
	return 0, specerr.New(specerr.DiceNotAllowed, specerr.NoPosition)
}

// EvaluateDiceFree evaluates expr, which must contain no dice, with the given
// variables. Dice are specerr.DiceNotAllowed; evaluation errors keep their
// code and position. Errors without a subject get subject.
func EvaluateDiceFree(expr *dice.Expression, variables map[string]int64, subject string) (int64, error) {
	return evaluateDiceFree(expr, variables, subject)
}

// evaluateDiceFree evaluates a dice-free expression, attaching subject to
// errors.
func evaluateDiceFree(expr *dice.Expression, variables map[string]int64, subject string) (int64, error) {
	if err := requireNoDice(expr, subject); err != nil {
		return 0, err
	}
	result, err := expr.Evaluate(noDice{}, variables)
	if err != nil {
		return 0, specerr.WithSubject(err, subject)
	}
	return result.Total, nil
}
