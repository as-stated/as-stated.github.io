import Mathlib.Basic.Real.Basic
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Linarith
import Mathlib.Tactic.Ring
import Mathlib.Tactic.FieldSimp
import Mathlib.Tactic.Positivity

namespace ConicUpdate
noncomputable section

def perspectiveUpdate (c u v : ℝ) := u^2/v + u + c*u^2/2

theorem every_interior_value_above_infimum (c u v : ℝ) (hc : 0 < c) (hv : 0 < v) :
    -1/(2*c) < perspectiveUpdate c u v := by
  have hn := ne_of_gt hc
  have h : perspectiveUpdate c u v + 1/(2*c) =
      u^2/v + c/2*(u+1/c)^2 := by
    unfold perspectiveUpdate
    field_simp [hn, ne_of_gt hv]
    ring
  have hp : 0 < u^2/v + c/2*(u+1/c)^2 := by
    by_cases hu : u = 0
    · rw [hu]
      positivity
    · exact add_pos_of_pos_of_nonneg (div_pos (by positivity) hv) (by positivity)
  rw [← h] at hp
  rw [neg_div]
  linarith only [hp]

theorem arbitrarily_near_infimum (c ε : ℝ) (hc : 0 < c) (he : 0 < ε) :
    ∃ u v : ℝ, 0 < v ∧ perspectiveUpdate c u v < -1/(2*c)+ε := by
  refine ⟨-1/c, 2/(c^2*ε), by positivity, ?_⟩
  have h : perspectiveUpdate c (-1/c) (2/(c^2*ε)) = -1/(2*c)+ε/2 := by
    unfold perspectiveUpdate
    field_simp [ne_of_gt hc, ne_of_gt he]
    ring
  linarith

def localMin (z : ℚ) := -z/3
def localObjective (z x : ℚ) := x^2 + z*x + x^2/2
def reflect (z : ℚ) := -|z|
def liftedStep (z : ℚ) := reflect (z+2*localMin z)
def printedSecondStep (z : ℚ) :=
  z+2*(localMin z+reflect (localMin (liftedStep z)))

theorem unique_quadratic_minimizer (z x : ℚ) (hx : x ≠ localMin z) :
    localObjective z (localMin z) < localObjective z x := by
  have hs : 0 < (x-localMin z)^2 := by positivity
  unfold localMin at hs
  unfold localObjective localMin
  nlinarith

theorem expanded_second_reflection_wrong :
    localMin 3 = -1 ∧ liftedStep 3 = -1 ∧
    localMin (liftedStep 3) = 1/3 ∧ liftedStep (liftedStep 3) = -1/3 ∧
    printedSecondStep 3 = 1/3 ∧ liftedStep (liftedStep 3) ≠ printedSecondStep 3 := by
  norm_num [localMin,liftedStep,printedSecondStep,reflect]

#print axioms ConicUpdate.every_interior_value_above_infimum
#print axioms ConicUpdate.arbitrarily_near_infimum
#print axioms ConicUpdate.unique_quadratic_minimizer
#print axioms ConicUpdate.expanded_second_reflection_wrong
end
end ConicUpdate



