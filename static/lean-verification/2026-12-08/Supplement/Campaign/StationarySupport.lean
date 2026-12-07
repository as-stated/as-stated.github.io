import Mathlib.Analysis.SpecialFunctions.Log.Basic
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Linarith
import Mathlib.Tactic.FinCases
import Mathlib.Algebra.BigOperators.Fin

namespace StationarySupport

set_option maxHeartbeats 5000000

noncomputable section

def transition (i j : Fin 4) : ℚ :=
  if i = 3 then if j = 3 then 1 else 0 else
  if j = 3 then 0 else
  if i = 0 then if j = 2 then 0 else 1/2 else
  if i = 1 then if j = 2 then 2/3 else 1/6 else 1/3
def stationary (i : Fin 4) : ℚ := if i = 3 then 0 else 1/3
def atAbsorbing (i : Fin 4) : ℚ := if i = 3 then 1 else 0
def twoStep (i j : Fin 4) : ℚ := ∑ k, transition i k * transition k j

theorem stationary_support_does_not_determine_every_transition_row :
    (∀ i j, 0 ≤ transition i j) ∧ (∀ i, (∑ j, transition i j) = 1) ∧
    (∀ i, 0 ≤ stationary i ∧ 0 ≤ atAbsorbing i) ∧
    (∑ i, stationary i) = 1 ∧ (∑ i, atAbsorbing i) = 1 ∧
    (∀ j, (∑ i, stationary i * transition i j) = stationary j) ∧
    (∀ j, (∑ i, atAbsorbing i * transition i j) = atAbsorbing j) ∧
    (∀ i j, stationary i * twoStep i j = stationary i * stationary j) ∧
    stationary 0 * transition 0 0 ≠ stationary 0 * stationary 0 ∧
    twoStep 3 3 ≠ stationary 3 ∧ stationary ≠ atAbsorbing := by
  refine ⟨?_,?_,?_,?_,?_,?_,?_,?_,?_,?_,?_⟩
  · intro i j
    fin_cases i <;> fin_cases j <;> norm_num [transition]
  · intro i
    fin_cases i <;> norm_num [transition,Fin.sum_univ_succ]
  · intro i
    fin_cases i <;> norm_num [stationary,atAbsorbing]
  · norm_num [stationary,Fin.sum_univ_succ]
  · norm_num [atAbsorbing,Fin.sum_univ_succ]
  · intro j
    fin_cases j <;> norm_num [stationary,transition,Fin.sum_univ_succ]
  · intro j
    fin_cases j <;> norm_num [atAbsorbing,transition,Fin.sum_univ_succ]
  · intro i j
    fin_cases i <;> fin_cases j <;> norm_num [stationary,twoStep,transition,Fin.sum_univ_succ]
  · norm_num [stationary,transition]
  · norm_num [stationary,twoStep,transition,Fin.sum_univ_succ]
  · intro h
    have he := congrFun h 3
    norm_num [stationary,atAbsorbing] at he

def gapTransition : ℕ → Fin 4 → Fin 4 → ℚ
  | 0 => twoStep
  | n+1 => fun i j => ∑ k, gapTransition n i k * transition k j

lemma after_any_gap_on_stationary_support (n : ℕ) (i j : Fin 4) (hi : i ≠ 3) :
    gapTransition n i j = stationary j := by
  obtain ⟨_,_,_,_,_,hs,_,hind,_,_,_⟩ := stationary_support_does_not_determine_every_transition_row
  have hpi : stationary i ≠ 0 := by simp [stationary,hi]
  induction n generalizing j with
  | zero =>
    change twoStep i j = stationary j
    exact mul_left_cancel₀ hpi (hind i j)
  | succ n ih =>
    unfold gapTransition
    simp_rw [ih]
    exact hs j

def separatedCylinderWeight (initialMass : ℚ) (last : Fin 4) (n : ℕ)
    (first : Fin 4) (suffix : ℚ) :=
  initialMass * gapTransition n last first * suffix

theorem arbitrary_separated_markov_cylinders_factor :
    ∀ (initialMass suffix : ℚ) (last first : Fin 4) (n : ℕ),
      last ≠ 3 ∨ initialMass = 0 →
      separatedCylinderWeight initialMass last n first suffix = initialMass * (stationary first * suffix) := by
  intro initialMass suffix last first n h
  rcases h with hs | hz
  · rw [separatedCylinderWeight,after_any_gap_on_stationary_support n last first hs,mul_assoc]
  · simp [separatedCylinderWeight,hz]


end

end StationarySupport

#print axioms StationarySupport.stationary_support_does_not_determine_every_transition_row

#print axioms StationarySupport.after_any_gap_on_stationary_support
#print axioms StationarySupport.arbitrary_separated_markov_cylinders_factor
