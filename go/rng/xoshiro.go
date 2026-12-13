package rng

import "math/bits"

// Xoshiro128StarStar is the deterministic xoshiro128** 1.1 generator, seeded
// with SplitMix64. It is not suitable where unpredictability matters; use
// SystemRandom for that.
type Xoshiro128StarStar struct {
	s [4]uint32
}

// NewXoshiro128StarStar returns a generator seeded with seed. Every uint64 is a
// valid seed.
func NewXoshiro128StarStar(seed uint64) *Xoshiro128StarStar {
	x := seed
	splitmix64 := func() uint64 {
		x += 0x9E3779B97F4A7C15
		z := x
		z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9
		z = (z ^ (z >> 27)) * 0x94D049BB133111EB
		return z ^ (z >> 31)
	}
	a := splitmix64()
	b := splitmix64()
	return &Xoshiro128StarStar{s: [4]uint32{uint32(a), uint32(a >> 32), uint32(b), uint32(b >> 32)}}
}

// State returns the current four 32-bit state words.
func (r *Xoshiro128StarStar) State() [4]uint32 {
	return r.s
}

// NextUint32 implements RandomSource.
func (r *Xoshiro128StarStar) NextUint32() uint32 {
	s := &r.s
	result := bits.RotateLeft32(s[1]*5, 7) * 9
	t := s[1] << 9
	s[2] ^= s[0]
	s[3] ^= s[1]
	s[1] ^= s[2]
	s[0] ^= s[3]
	s[2] ^= t
	s[3] = bits.RotateLeft32(s[3], 11)
	return result
}

// IntBetween implements RandomSource.
func (r *Xoshiro128StarStar) IntBetween(lo, hi int64) (int64, error) {
	return intBetween(r.NextUint32, lo, hi)
}
