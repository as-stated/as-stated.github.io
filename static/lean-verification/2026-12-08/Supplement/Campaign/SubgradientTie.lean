import Mathlib.Analysis.SpecialFunctions.Log.Basic
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Linarith
import Mathlib.Algebra.BigOperators.Fin

namespace SubgradientTie

noncomputable section

def pinball (q score : ℝ) := |q-score| / 2
def run : ℕ → ℝ
  | 0 => 0
  | n+1 => run n - 1*0
def strictError (n : ℕ) : ℝ := if run n < 0 then 1 else 0
def adversarialBound (T batch Ks Kq etaStart etaLast : ℝ) :=
  2*batch*(Ks+Kq+etaStart)/(T*etaLast)+(batch-1)/T

theorem literal_tie_subgradient_can_violate_the_bound :
    (∀ c : ℝ, pinball 0 0 + 0*(c-0) ≤ pinball c 0) ∧
    (∀ n, run n=0 ∧ strictError n=0) ∧
    |(∑ n ∈ Finset.range 9,strictError n)/9 - 1/2| >
      adversarialBound 9 1 0 1 1 1 := by
  have hr : ∀ n, run n=0 := by
    intro n
    induction n with
    | zero => rfl
    | succ n ih => simp [run,ih]
  have he : ∀ n, strictError n=0 := by intro n; simp [strictError,hr]
  refine ⟨?_,fun n => ⟨hr n,he n⟩,?_⟩
  · intro c
    simp [pinball]; positivity
  · norm_num [he,adversarialBound]

end

end SubgradientTie

#print axioms SubgradientTie.literal_tie_subgradient_can_violate_the_bound
