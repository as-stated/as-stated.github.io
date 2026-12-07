import Mathlib.Analysis.Calculus.Deriv.Basic
import Mathlib.Analysis.SpecialFunctions.Log.Basic
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Linarith
import Mathlib.Tactic.FinCases
import Mathlib.Algebra.BigOperators.Fin

namespace BoundarySolution

noncomputable section

def flow (s e w i : ℝ) : ℝ × ℝ × ℝ × ℝ :=
  (1 - s - s*(4*e+w+i), s*(4*e+w+i) - 3*e, e-3*w, e-2*i)
def reproductionNumber : ℝ := 4/3 + 1/9 + 1/6

theorem full_nonnegative_domain_contains_a_distinct_stationary_state :
    reproductionNumber > 1 ∧
    flow 1 0 0 0 = (0,0,0,0) ∧
    flow (18/29) (11/87) (11/261) (11/174) = (0,0,0,0) ∧
    (0 : ℝ) ≤ 1 ∧ (0 : ℝ) < 18/29 ∧ (0 : ℝ) < 11/87 ∧
    (0 : ℝ) < 11/261 ∧ (0 : ℝ) < 11/174 ∧
    ¬ (∀ s e w i : ℝ, 0 ≤ s → 0 ≤ e → 0 ≤ w → 0 ≤ i →
      flow s e w i = (0,0,0,0) →
      (s,e,w,i) = (18/29, 11/87, 11/261,11/174)) := by
  refine ⟨by norm_num [reproductionNumber], by norm_num [flow], by norm_num [flow],
    by norm_num, by norm_num, by norm_num, by norm_num, by norm_num, ?_⟩
  intro h
  have hf := h 1 0 0 0 (by norm_num) (by norm_num) (by norm_num) (by norm_num)
    (by norm_num [flow])
  have he := congrArg Prod.fst hf
  norm_num at he

def stationaryS (_ : ℝ) : ℝ := 1
def stationaryE (_ : ℝ) : ℝ := 0
def stationaryW (_ : ℝ) : ℝ := 0
def stationaryI (_ : ℝ) : ℝ := 0

theorem stationary_solution_does_not_approach_endemic_equilibrium :
    (∀ t : ℝ, HasDerivAt stationaryS 0 t ∧ HasDerivAt stationaryE 0 t ∧
      HasDerivAt stationaryW 0 t ∧ HasDerivAt stationaryI 0 t ∧
      flow (stationaryS t) (stationaryE t) (stationaryW t) (stationaryI t) = (0,0,0,0)) ∧
    ∃ ε : ℝ, 0 < ε ∧ ∀ t : ℝ, ε ≤ |stationaryS t - 18/29| := by
  refine ⟨?_,1/4,by norm_num,?_⟩
  · intro t
    refine ⟨?_,?_,?_,?_,?_⟩
    · exact hasDerivAt_const t (1 : ℝ)
    · exact hasDerivAt_const t (0 : ℝ)
    · exact hasDerivAt_const t (0 : ℝ)
    · exact hasDerivAt_const t (0 : ℝ)
    · norm_num [stationaryS,stationaryE,stationaryW,stationaryI,flow]
  · intro t
    norm_num [stationaryS,abs_of_nonneg]

end

end BoundarySolution

#print axioms BoundarySolution.full_nonnegative_domain_contains_a_distinct_stationary_state

#print axioms BoundarySolution.stationary_solution_does_not_approach_endemic_equilibrium
