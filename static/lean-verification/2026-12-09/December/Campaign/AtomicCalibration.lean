import Mathlib.Data.Rat.Lemmas
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Linarith

namespace AtomicCalibration

def prob (f : ℚ → Bool) : ℚ :=
  ((if f 0 then 1 else 0) + (if f 1 then 1 else 0)) / 2

def cdf (q : ℚ) := prob (fun t => decide (t ≤ q))
def tail (q : ℚ) := prob (fun t => decide (q < t-1))
def adjacent (lo hi : ℚ) := prob (fun t => decide (lo < t ∧ t ≤ hi))
def couplingFailure (s : ℚ) := prob (fun t => decide (s < |(t-1)-t|))
def proxy (s : ℚ) : ℚ := if s < 1 then 1 else 0

theorem proxy_bounds_failure (s : ℚ) : couplingFailure s = proxy s := by
  by_cases h : s < 1 <;> norm_num [couplingFailure,proxy,prob,h]

theorem lowest_quantile_zero :
    cdf 0 ≥ 1-(3/4) ∧ ∀ t : ℚ, t < 0 → cdf t < 1-(3/4) := by
  constructor
  · norm_num [cdf,prob]
  · intro t ht
    have h0 : ¬ (0 : ℚ) ≤ t := not_le.mpr ht
    have h1 : ¬ (1 : ℚ) ≤ t := not_le.mpr (by linarith)
    norm_num [cdf,prob,h0,h1]

theorem strict_tail_calibration_fails :
    |tail 0 - 3/4| > proxy 1 + max (adjacent (-1) 0) (adjacent 0 1) := by
  norm_num [tail, proxy, adjacent, prob, max_def]

#print axioms AtomicCalibration.proxy_bounds_failure
#print axioms AtomicCalibration.lowest_quantile_zero
#print axioms AtomicCalibration.strict_tail_calibration_fails
end AtomicCalibration

