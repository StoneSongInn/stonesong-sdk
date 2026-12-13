// Package dice parses and evaluates dice notation and formulas (layer 1), as
// specified in spec/expressions.md.
//
//	expr, err := dice.Parse("1d20 + bonus")
//	result, err := expr.Evaluate(rng.NewXoshiro128StarStar(42), map[string]int64{"bonus": 5})
//	fmt.Println(result.Total) // 20
package dice

import (
	"math/big"
	"sort"
	"strconv"
	"strings"

	"github.com/StoneSongInn/stonesong-sdk/go/rng"
	"github.com/StoneSongInn/stonesong-sdk/go/specerr"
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

// ScaleDice returns a new expression in which every dice term's count is
// multiplied by factor; selectors are unchanged ("1d6 + 2" becomes
// "(2d6 + 2)"). The result's text is its canonical form, parsed again so the
// limits apply. A factor below 1 is specerr.InvalidRange (no position); a
// count beyond the limits is the parse error of the new text, such as
// specerr.DiceCountOutOfRange.
func (e *Expression) ScaleDice(factor int64) (*Expression, error) {
	if factor < 1 {
		return nil, specerr.New(specerr.InvalidRange, specerr.NoPosition)
	}
	return e.transform(func(node *DiceNode) string {
		count := new(big.Int).Mul(big.NewInt(int64(node.Count)), big.NewInt(factor))
		return diceText(node, count.String())
	})
}

// ReplaceDice returns a new expression in which the dice term at the
// zero-based index (evaluation order, as in DiceNodes) is replaced with term,
// a single dice term in dice notation: ReplaceDice(0, "2d20kh1") turns
// "1d20 + 5" into "(2d20kh1 + 5)". The result's text is its canonical form.
// An index with no dice term, or a term that is not exactly one valid dice
// term, is specerr.InvalidRange (no position).
func (e *Expression) ReplaceDice(index int, term string) (*Expression, error) {
	nodes := e.DiceNodes()
	if index < 0 || index >= len(nodes) {
		return nil, specerr.New(specerr.InvalidRange, specerr.NoPosition)
	}
	parsed, err := parse(term)
	replacement, ok := parsed.(*DiceNode)
	if err != nil || !ok {
		return nil, specerr.New(specerr.InvalidRange, specerr.NoPosition)
	}
	target := nodes[index]
	return e.transform(func(node *DiceNode) string {
		if node == target {
			return replacement.Canonical()
		}
		return node.Canonical()
	})
}

// transform renders the canonical form with each dice term's text given by
// diceText, then parses the result.
func (e *Expression) transform(diceText func(*DiceNode) string) (*Expression, error) {
	return Parse(render(e.root, diceText))
}

// diceText renders a dice term with the given count text.
func diceText(node *DiceNode, count string) string {
	text := count + "d" + strconv.FormatInt(node.Sides, 10)
	if node.Selector != nil {
		text += node.Selector.Mode.Short() + strconv.Itoa(node.Selector.Count)
	}
	return text
}

// render returns the canonical form of node, with each dice term's text
// given by diceText.
func render(node Node, diceText func(*DiceNode) string) string {
	switch n := node.(type) {
	case *DiceNode:
		return diceText(n)
	case *UnaryNode:
		return "(" + string(n.Operator) + render(n.Operand, diceText) + ")"
	case *BinaryNode:
		return "(" + render(n.Left, diceText) + " " + string(n.Operator) + " " + render(n.Right, diceText) + ")"
	case *CallNode:
		parts := make([]string, len(n.Arguments))
		for i, argument := range n.Arguments {
			parts[i] = render(argument, diceText)
		}
		return n.Name + "(" + strings.Join(parts, ", ") + ")"
	}
	return node.Canonical()
}
