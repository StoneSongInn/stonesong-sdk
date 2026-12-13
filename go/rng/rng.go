// Package rng provides random number generation (layer 0), as specified in
// spec/rng.md.
//
// Xoshiro128StarStar is deterministic: the same seed produces the same values
// in every stonesong-sdk language. SystemRandom draws from the operating
// system's cryptographic source.
package rng

import (
	"crypto/rand"
	"encoding/binary"

	"github.com/StoneSongInn/stonesong-sdk/go/specerr"
)

// MaxSafeInteger is the largest integer every implementation represents
// exactly (2^53 - 1).
const MaxSafeInteger = 1<<53 - 1

const twoTo32 = 1 << 32

// RandomSource is a source of uniformly distributed random integers.
type RandomSource interface {
	// NextUint32 returns the next integer in [0, 2^32 - 1].
	NextUint32() uint32
	// IntBetween returns a uniformly distributed integer in [lo, hi]
	// (inclusive). It fails with specerr.InvalidRange unless lo <= hi, both
	// are within [-(2^53 - 1), 2^53 - 1], and the range spans at most 2^32
	// values.
	IntBetween(lo, hi int64) (int64, error)
}

// intBetween implements RandomSource.IntBetween for any NextUint32 function,
// exactly as spec/rng.md requires.
func intBetween(next func() uint32, lo, hi int64) (int64, error) {
	if lo > hi || lo < -MaxSafeInteger || hi > MaxSafeInteger || uint64(hi-lo) >= twoTo32 {
		return 0, specerr.New(specerr.InvalidRange, specerr.NoPosition)
	}
	n := uint64(hi-lo) + 1
	limit := twoTo32 - twoTo32%n
	for {
		x := uint64(next())
		if x < limit {
			return lo + int64(x%n), nil
		}
	}
}

// SystemRandom is a non-deterministic RandomSource backed by crypto/rand.
type SystemRandom struct{}

// NewSystemRandom returns a SystemRandom.
func NewSystemRandom() *SystemRandom {
	return &SystemRandom{}
}

// NextUint32 implements RandomSource. It panics if the operating system's
// random source fails, which crypto/rand treats as unrecoverable.
func (r *SystemRandom) NextUint32() uint32 {
	var buf [4]byte
	if _, err := rand.Read(buf[:]); err != nil {
		panic("rng: crypto/rand failed: " + err.Error())
	}
	return binary.LittleEndian.Uint32(buf[:])
}

// IntBetween implements RandomSource.
func (r *SystemRandom) IntBetween(lo, hi int64) (int64, error) {
	return intBetween(r.NextUint32, lo, hi)
}
