import Mathlib.Analysis.Real.Sqrt
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Ring
import Mathlib.Tactic.Linarith
import Mathlib.Tactic.FieldSimp
import Mathlib.Tactic.Positivity

namespace EscapingOrbit
noncomputable section

def g (x : ℝ) := x + (1-x)/(1+x^2)
def z (t : ℕ) := Real.sqrt ((t : ℝ)+4)
def e (t : ℕ) := z (t+1)-z t + (z t-1)/(1+(z t)^2)
def update (t : ℕ) (x : ℝ) := g x + e t
def orbit : ℕ → ℝ
  | 0 => 2
  | t+1 => update t (orbit t)

theorem limiting_map_fixed_point (x : ℝ) : g x = x ↔ x = 1 := by
  have h : 1 + x^2 ≠ 0 := ne_of_gt (by positivity)
  unfold g
  constructor
  · intro hx
    field_simp at hx
    linarith
  · rintro rfl
    norm_num

theorem distance_factor_identity (x : ℝ) :
    g x - 1 = (x-1)*x^2/(1+x^2) ∧
    0 ≤ x^2/(1+x^2) ∧ x^2/(1+x^2) < 1 := by
  have hp : 0 < 1+x^2 := by positivity
  constructor
  · unfold g
    field_simp
    ring
  exact ⟨by positivity, (div_lt_one hp).2 (by linarith)⟩

theorem explicit_orbit (t : ℕ) : orbit t = z t := by
  induction t with
  | zero =>
    have h : Real.sqrt 4 = 2 := by
      rw [show (4:ℝ) = 2^2 by norm_num, Real.sqrt_sq (by norm_num)]
    simpa [orbit,z] using h.symm
  | succ t ih =>
    change update t (orbit t) = z (t+1)
    rw [ih]
    unfold update g e
    have h : 0 < 1+z t^2 := by positivity
    field_simp
    ring

theorem orbit_exceeds_arbitrary_squared_threshold (t : ℕ) (R : ℝ) (h : R^2 < (t:ℝ)+4) :
    R < orbit t := by
  rw [explicit_orbit]
  have hp : 0 ≤ z t := Real.sqrt_nonneg _
  have hs : z t^2 = (t:ℝ)+4 := Real.sq_sqrt (by positivity)
  nlinarith

theorem uniform_error_bound (t : ℕ) (x : ℝ) :
    0 < update t x - g x ∧ update t x - g x ≤ 2 / z t := by
  have hz : 0 ≤ z t := Real.sqrt_nonneg _
  have hz' : 0 ≤ z (t+1) := Real.sqrt_nonneg _
  have sq : z t^2 = (t:ℝ)+4 := Real.sq_sqrt (by positivity)
  have sq' : z (t+1)^2 = (t:ℝ)+1+4 := by
    unfold z
    rw [Real.sq_sqrt (by positivity), Nat.cast_add, Nat.cast_one]
  have ht : 0 ≤ (t:ℝ) := by positivity
  have h1 : 1 < z t := by nlinarith
  have hl : z t < z (t+1) := by nlinarith
  have hZ : 0 < z t := by linarith
  have hD : 0 < 1+z t^2 := by positivity
  have hd : z (t+1)-z t ≤ 1/z t := (le_div_iff₀ hZ).2 (by nlinarith)
  have hh : (z t-1)/(1+z t^2) ≤ 1/z t := by
    apply (div_le_div_iff₀ hD hZ).2
    nlinarith
  have hF : 0 < z (t+1)-z t := by linarith
  have hP : 0 < (z t-1)/(1+z t^2) := div_pos (by linarith) hD
  unfold update e
  constructor
  · linarith
  · rw [show (2:ℝ) / z t = 1/z t+1/z t by ring]
    linarith

#print axioms EscapingOrbit.uniform_error_bound
#print axioms EscapingOrbit.limiting_map_fixed_point
#print axioms EscapingOrbit.distance_factor_identity
#print axioms EscapingOrbit.explicit_orbit
#print axioms EscapingOrbit.orbit_exceeds_arbitrary_squared_threshold
end
end EscapingOrbit


