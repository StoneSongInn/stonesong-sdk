package dice

import "sort"

// SelectorMode says which dice a Selector keeps or drops.
type SelectorMode string

// Selector modes. The string values are part of the cross-language contract.
const (
	KeepHighest SelectorMode = "keep_highest"
	KeepLowest  SelectorMode = "keep_lowest"
	DropHighest SelectorMode = "drop_highest"
	DropLowest  SelectorMode = "drop_lowest"
)

// Short returns the canonical notation suffix: kh, kl, dh, or dl.
func (m SelectorMode) Short() string {
	switch m {
	case KeepHighest:
		return "kh"
	case KeepLowest:
		return "kl"
	case DropHighest:
		return "dh"
	default:
		return "dl"
	}
}

// Selector keeps or drops some dice of a term, such as kh3 in 4d6kh3.
type Selector struct {
	Mode  SelectorMode `json:"mode"`
	Count int          `json:"count"`
}

// Kept reports, for each rolled value, whether it is kept. Ties go to the die
// rolled earlier, as spec/expressions.md requires.
func (s Selector) Kept(values []int64) []bool {
	mode, n := s.Mode, s.Count
	switch mode {
	case DropHighest:
		mode, n = KeepLowest, len(values)-n
	case DropLowest:
		mode, n = KeepHighest, len(values)-n
	}
	order := make([]int, len(values))
	for i := range order {
		order[i] = i
	}
	sort.SliceStable(order, func(a, b int) bool {
		if mode == KeepHighest {
			return values[order[a]] > values[order[b]]
		}
		return values[order[a]] < values[order[b]]
	})
	kept := make([]bool, len(values))
	for _, i := range order[:n] {
		kept[i] = true
	}
	return kept
}

// DieRoll is one rolled die.
type DieRoll struct {
	Value int64 `json:"value"`
	Kept  bool  `json:"kept"`
}

// DiceRoll is the outcome of one dice term, such as 4d6kh3.
type DiceRoll struct {
	Notation string    `json:"notation"`
	Position int       `json:"position"`
	Count    int       `json:"count"`
	Sides    int64     `json:"sides"`
	Selector *Selector `json:"selector"`
	Rolls    []DieRoll `json:"rolls"`
	Subtotal int64     `json:"subtotal"`
}

// RollResult is the result of evaluating an expression. Its JSON encoding is
// the form defined by spec/schemas/roll-result.schema.json.
type RollResult struct {
	Expression string     `json:"expression"`
	Total      int64      `json:"total"`
	Dice       []DiceRoll `json:"dice"`
}
