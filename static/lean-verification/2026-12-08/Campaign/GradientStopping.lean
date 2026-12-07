import Mathlib.Analysis.SpecialFunctions.Log.Basic
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Linarith
import Mathlib.Tactic.FinCases
import Mathlib.Algebra.BigOperators.Fin

namespace GradientStopping

noncomputable section

def target (i j : Fin 2) : ℝ :=
  if i = j then if i = 0 then 1 else 2 else 0
def firstColumn (i : Fin 2) : ℝ := if i = 0 then 1 else 0
def otherColumn (c : ℝ) (i : Fin 2) : ℝ := if i = 0 then 0 else c
def residual (u v : Fin 2 → ℝ) (i j : Fin 2) := u i * v j - target i j
def objective (u v : Fin 2 → ℝ) := (∑ i, ∑ j, residual u v i j ^ 2) / 2
def gradU (u v : Fin 2 → ℝ) (i : Fin 2) := ∑ j, residual u v i j * v j
def gradV (u v : Fin 2 → ℝ) (j : Fin 2) := ∑ i, residual u v i j * u i

theorem identity_column_initialization_stops_at_nonminimizer :
    firstColumn 0 = 1 ∧
    (∀ i, gradU firstColumn firstColumn i = 0 ∧ gradV firstColumn firstColumn i = 0) ∧
    (∀ tolerance : ℝ, 0 < tolerance →
      Real.sqrt ((∑ i, gradU firstColumn firstColumn i ^ 2) +
        (∑ i, gradV firstColumn firstColumn i ^ 2)) ≤ tolerance) ∧
    objective (otherColumn 2) (otherColumn 1) < objective firstColumn firstColumn := by
  have hz : ∀ i, gradU firstColumn firstColumn i = 0 ∧ gradV firstColumn firstColumn i = 0 := by
    intro i
    fin_cases i <;> norm_num [gradU, gradV, residual, target, firstColumn, Fin.sum_univ_succ]
  refine ⟨by simp [firstColumn], hz, ?_, ?_⟩
  · intro tolerance ht
    simp [fun i => (hz i).1, fun i => (hz i).2, le_of_lt ht]
  · norm_num [objective, residual, target, firstColumn, otherColumn, Fin.sum_univ_succ]

end

end GradientStopping

#print axioms GradientStopping.identity_column_initialization_stops_at_nonminimizer

