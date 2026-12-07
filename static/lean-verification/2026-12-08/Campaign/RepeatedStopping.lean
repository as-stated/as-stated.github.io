import Mathlib.Analysis.SpecialFunctions.Log.Basic
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Linarith
import Mathlib.Tactic.FinCases
import Mathlib.Algebra.BigOperators.Fin

namespace RepeatedStopping


def stoppingLaw (p : ℚ) : Fin 3 → ℚ := fun i => if i.val = 0 then p else if i.val = 1 then (1-p)*p else (1-p)^2
def bernoulli (p : ℚ) : Fin 2 → ℚ := fun i => if i.val = 0 then p else 1-p
def moment {n : ℕ} (p q : Fin n → ℚ) := ∑ i, (p i)^2 / q i
def stageLaw (p : ℚ) (stage : ℕ) : ℚ :=
  if stage < 2 then (1-p)^stage * p else (1-p)^2
def baseOutput (stage : ℕ) (_ : Bool) : ℕ := stage
def chargedExpBudget (train stop : ℚ) := max train stop
def output {α : Type*} (stages : List α) (halts : α → Bool) : Option α :=
  stages.find? halts

theorem per_call_budget_undercharges_stopping_law :
    (∀ i, 0 < stoppingLaw (1/3) i ∧ 0 < stoppingLaw (2/3) i) ∧
    (∑ i, stoppingLaw (1/3) i) = 1 ∧ (∑ i, stoppingLaw (2/3) i) = 1 ∧
    moment (bernoulli (1/3)) (bernoulli (2/3)) = 3/2 ∧
    moment (bernoulli (2/3)) (bernoulli (1/3)) = 3/2 ∧
    (∀ p : ℚ, ∀ i : Fin 3, stoppingLaw p i = stageLaw p i.val) ∧
    (∀ stage, baseOutput stage false = baseOutput stage true) ∧
    moment (stoppingLaw (1/3)) (stoppingLaw (2/3)) / chargedExpBudget 1 (3/2) = 13/9 ∧
    (13/9 : ℚ) > 1 := by
  constructor
  · intro i
    fin_cases i <;> norm_num [stoppingLaw]
  · refine ⟨?_,?_,?_,?_,?_,fun _ => rfl,?_,by norm_num⟩
    all_goals first
      | intro p i
        fin_cases i <;> norm_num [stoppingLaw,stageLaw]
      | norm_num [moment,stoppingLaw,bernoulli,Fin.sum_univ_succ,chargedExpBudget,max_def]

theorem admissible_constant_continue_has_no_output :
    (0 : ℕ) < 1 ∧
      (∀ x y : Bool, (fun _ : Bool => false) x = (fun _ : Bool => false) y) ∧
      baseOutput 1 false = baseOutput 1 true ∧
      output [(1 : ℕ)] (fun _ => false) = none := by
  exact ⟨by decide, fun _ _ => rfl, rfl, rfl⟩

end RepeatedStopping

#print axioms RepeatedStopping.per_call_budget_undercharges_stopping_law
#print axioms RepeatedStopping.admissible_constant_continue_has_no_output





