import Mathlib.Basic.Real.Basic
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Ring
import Mathlib.Tactic.Linarith
import Mathlib.Tactic.Positivity

namespace ImaginaryStability

abbrev Vec := ℚ × ℚ × ℚ × ℚ
abbrev Tableau := ℚ × ℚ × ℚ × ℚ × ℚ × ℚ

def stage (A : Tableau) (x : Vec) : Vec :=
  (0, A.1 * x.1, A.2.1 * x.1 + A.2.2.1 * x.2.1,
   A.2.2.2.1 * x.1 + A.2.2.2.2.1 * x.2.1 + A.2.2.2.2.2 * x.2.2.1)

def dot (b x : Vec) : ℚ :=
  b.1*x.1 + b.2.1*x.2.1 + b.2.2.1*x.2.2.1 + b.2.2.2*x.2.2.2

def sqr (x : Vec) : Vec := (x.1^2, x.2.1^2, x.2.2.1^2, x.2.2.2^2)

def data (A : Tableau) (b : Vec) :=
  let one : Vec := (1, 1, 1, 1)
  let c := stage A one
  (dot b one, dot b c, dot b (stage A c), dot b (stage A (stage A c)), dot b (sqr c))

theorem first_tableau :
    data (1/2, 0, 1, 5/11, 0, 6/11) (1/6, 2/3, -5/3, 11/6)
      = (1, 1/2, 1/6, 1/2, 1/3) := by
  norm_num [data, stage, dot, sqr]

theorem second_tableau :
    data (1, 0, 1, 0, 0, 1) (1/2, 1/4, 1/8, 1/8)
      = (1, 1/2, 1/4, 1/8, 1/2) := by
  norm_num [data, stage, dot, sqr]

noncomputable def delta (p3 p4 y : ℝ) :=
  (1 - y^2/2 + p4*y^4)^2 + (y - p3*y^3)^2 - 1

theorem first_has_no_stability_interval :
    (1/2 : ℝ) < 1 ∧ ∀ y : ℝ, y ≠ 0 → 0 < delta (1/6) (1/2) y := by
  constructor
  · norm_num
  intro y hy
  have ht : 0 < y^4 := by positivity
  have hp : 0 < 9*y^4 - 17*y^2 + 33 := by
    nlinarith [sq_nonneg (18*y^2-17)]
  have h : delta (1/6) (1/2) y = y^4 * (9*y^4-17*y^2+33)/36 := by
    unfold delta
    ring
  rw [h]
  exact div_pos (mul_pos ht hp) (by norm_num)

theorem second_has_stability_interval :
    (1/4 : ℝ) < 1/2 ∧ ∀ y : ℝ, -2 ≤ y → y ≤ 2 → delta (1/4) (1/8) y ≤ 0 := by
  constructor
  · norm_num
  intro y hlo hhi
  have hsq : y^2 ≤ 4 := by nlinarith [mul_nonneg (sub_nonneg.mpr hhi) (show 0 ≤ y+2 by linarith)]
  have h : delta (1/4) (1/8) y = y^6 * (y^2 - 4)/64 := by
    unfold delta
    ring
  rw [h]
  apply div_nonpos_of_nonpos_of_nonneg
  · exact mul_nonpos_of_nonneg_of_nonpos (by positivity) (sub_nonpos.mpr hsq)
  · norm_num

theorem literal_even_branch_rejects_and_normalized_branch_is_zero :
    (0 : ℝ) < 1/8-4*(1/4)+3 ∧
    (24*(1/8 : ℝ))-4*(6*(1/4))+3 = 0 := by norm_num

#print axioms ImaginaryStability.literal_even_branch_rejects_and_normalized_branch_is_zero
#print axioms ImaginaryStability.first_tableau
#print axioms ImaginaryStability.second_tableau
#print axioms ImaginaryStability.first_has_no_stability_interval
#print axioms ImaginaryStability.second_has_stability_interval
end ImaginaryStability


