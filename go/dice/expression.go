// Package dice parses and evaluates dice notation and formulas (layer 1), as
// specified in spec/expressions.md.
//
//	expr, err := dice.Parse("1d20 + bonus")
//	result, err := expr.Evaluate(rng.NewXoshiro128StarStar(42), map[string]int64{"bonus": 5})
//	fmt.Println(result.Total) // 20
package dice

import (
	"sort"

	"github.com/ashahide/tabletopsdk/go/rng"
	"github.com/ashahide/tabletopsdk/go/specerr"
)

// Expression is a parsed dice expression or formula. It is immutable and may
// be evaluated any number of times.
type Expression struct {
	text string
	root Node
}

// Parse parses text. Errors are *specerr.Error values with parse error codes.
func Parse(text string) (*Expression, error) {
	root, err := parse(text)
	if err != nil {
		return nil, err
	}
	return &Expression{text: text, root: root}, nil
}

// Text returns the expression exactly as given.
func (e *Expression) Text() string { return e.text }

// String returns the expression exactly as given.
func (e *Expression) String() string { return e.text }

// Root returns the root node of the expression tree.
func (e *Expression) Root() Node { return e.root }

// Canonical returns the canonical form, for example ((-2d6) + (3 * 4)).
func (e *Expression) Canonical() string { return e.root.Canonical() }

// Variables returns the names of the variables the expression uses, sorted.
func (e *Expression) Variables() []string {
	set := map[string]struct{}{}
	e.root.collectVariables(set)
	names := make([]string, 0, len(set))
	for name := range set {
		names = append(names, name)
	}
	sort.Strings(names)
	return names
}

// DiceNodes returns the expression's dice terms, depth-first in evaluation
// order.
func (e *Expression) DiceNodes() []*DiceNode {
	var nodes []*DiceNode
	var walk func(Node)
	walk = func(node Node) {
		if dice, ok := node.(*DiceNode); ok {
			nodes = append(nodes, dice)
		}
		for _, child := range node.Children() {
			walk(child)
		}
	}
	walk(e.root)
	return nodes
}

// Evaluate rolls the dice and computes the total. A nil source uses a new
// SystemRandom. Errors are *specerr.Error values with evaluation error codes,
// or specerr.InvalidVariable if a variable is outside [-(2^53 - 1), 2^53 - 1].
func (e *Expression) Evaluate(source rng.RandomSource, variables map[string]int64) (*RollResult, error) {
	if source == nil {
		source = rng.NewSystemRandom()
	}
	values := make(map[string]int64, len(variables))
	for name, value := range variables {
		if value < -rng.MaxSafeInteger || value > rng.MaxSafeInteger {
			return nil, specerr.New(specerr.InvalidVariable, specerr.NoPosition)
		}
		values[name] = value
	}
	ctx := &evaluationContext{source: source, variables: values, dice: []DiceRoll{}}
	total, err := e.root.evaluate(ctx)
	if err != nil {
		return nil, err
	}
	return &RollResult{Expression: e.text, Total: total, Dice: ctx.dice}, nil
}

// Roll parses and evaluates text in one step. A nil source uses a new
// SystemRandom.
func Roll(text string, source rng.RandomSource, variables map[string]int64) (*RollResult, error) {
	expr, err := Parse(text)
	if err != nil {
		return nil, err
	}
	return expr.Evaluate(source, variables)
}
