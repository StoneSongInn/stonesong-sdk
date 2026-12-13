package rng

import (
	"errors"
	"slices"
	"testing"

	"github.com/StoneSongInn/stonesong-sdk/go/internal/conformance"
	"github.com/StoneSongInn/stonesong-sdk/go/specerr"
)

type countingSource struct {
	inner RandomSource
	draws int
}

func (c *countingSource) NextUint32() uint32 {
	c.draws++
	return c.inner.NextUint32()
}

func (c *countingSource) IntBetween(lo, hi int64) (int64, error) {
	return intBetween(c.NextUint32, lo, hi)
}

func TestXoshiro128StarStarVectors(t *testing.T) {
	var cases []struct {
		Name    string    `json:"name"`
		Seed    uint64    `json:"seed"`
		State   [4]uint32 `json:"state"`
		Outputs []uint32  `json:"outputs"`
	}
	conformance.Load(t, "rng/xoshiro128starstar.json", &cases)
	for _, tc := range cases {
		t.Run(tc.Name, func(t *testing.T) {
			r := NewXoshiro128StarStar(tc.Seed)
			if got := r.State(); got != tc.State {
				t.Fatalf("state = %v, want %v", got, tc.State)
			}
			got := make([]uint32, len(tc.Outputs))
			for i := range got {
				got[i] = r.NextUint32()
			}
			if !slices.Equal(got, tc.Outputs) {
				t.Errorf("outputs = %v, want %v", got, tc.Outputs)
			}
		})
	}
}

func TestIntBetweenVectors(t *testing.T) {
	var cases []struct {
		Name   string                 `json:"name"`
		Seed   uint64                 `json:"seed"`
		Lo     int64                  `json:"lo"`
		Hi     int64                  `json:"hi"`
		Values []int64                `json:"values"`
		Draws  int                    `json:"draws"`
		Error  *conformance.ErrorCase `json:"error"`
	}
	conformance.Load(t, "rng/int-between.json", &cases)
	for _, tc := range cases {
		t.Run(tc.Name, func(t *testing.T) {
			src := &countingSource{inner: NewXoshiro128StarStar(tc.Seed)}
			if tc.Error != nil {
				_, err := src.IntBetween(tc.Lo, tc.Hi)
				var specErr *specerr.Error
				if !errors.As(err, &specErr) || string(specErr.Code) != tc.Error.Code {
					t.Fatalf("error = %v, want %s", err, tc.Error.Code)
				}
				return
			}
			got := make([]int64, len(tc.Values))
			for i := range got {
				value, err := src.IntBetween(tc.Lo, tc.Hi)
				if err != nil {
					t.Fatal(err)
				}
				got[i] = value
			}
			if !slices.Equal(got, tc.Values) {
				t.Errorf("values = %v, want %v", got, tc.Values)
			}
			if src.draws != tc.Draws {
				t.Errorf("draws = %d, want %d", src.draws, tc.Draws)
			}
		})
	}
}

func TestSystemRandomRange(t *testing.T) {
	r := NewSystemRandom()
	seen := map[int64]bool{}
	for range 500 {
		v, err := r.IntBetween(1, 6)
		if err != nil {
			t.Fatal(err)
		}
		if v < 1 || v > 6 {
			t.Fatalf("value %d out of range", v)
		}
		seen[v] = true
	}
	if len(seen) < 2 {
		t.Error("SystemRandom produced a single value 500 times")
	}
}
