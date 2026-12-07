import Mathlib.Analysis.SpecialFunctions.Log.Basic
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Linarith
import Mathlib.Tactic.FinCases
import Mathlib.Algebra.BigOperators.Fin

namespace OneBasedIndexing

noncomputable section

def oneBased (length i : ℤ) : Prop := 1 ≤ i ∧ i ≤ length
def otherBranchSource (split position : ℤ) : ℤ := split - position + 1

theorem printed_branch_is_not_total :
    ¬ (∀ (length split position : ℤ), 1 ≤ split → split < length →
      oneBased length position → split < position →
      oneBased length (otherBranchSource split position)) := by
  intro h
  have bad := h 4 2 3 (by norm_num) (by norm_num) (by norm_num [oneBased]) (by norm_num)
  norm_num [oneBased, otherBranchSource] at bad

end

end OneBasedIndexing

#print axioms OneBasedIndexing.printed_branch_is_not_total


