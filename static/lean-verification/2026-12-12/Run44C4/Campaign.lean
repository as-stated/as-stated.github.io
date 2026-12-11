import Mathlib.Combinatorics.SimpleGraph.Basic
import Mathlib.Data.Finset.Card
import Mathlib.Data.Finset.Powerset
import Mathlib.Data.Fintype.Fin
import Mathlib.Algebra.BigOperators.Group.Finset.Basic

/- A finite certificate for the C4 defect in the stated Theorem 18 procedure.
   Vertices 0,1,2,3 are cyclically adjacent. -/
namespace Run44C4

def adjacent (u v : Fin 4) : Bool :=
  decide (u ≠ v ∧ ((u.val + 1) % 4 = v.val ∨ (v.val + 1) % 4 = u.val))

def missing (s : Finset (Fin 4)) : Nat :=
  s.sum fun u => (s.filter fun v => u.val < v.val ∧ adjacent u v = false).card

def defective (s : Finset (Fin 4)) (k : Nat) : Prop := missing s ≤ k
instance (s : Finset (Fin 4)) (k : Nat) : Decidable (defective s k) := by
  unfold defective
  infer_instance

def plex (s : Finset (Fin 4)) (k : Nat) : Prop :=
  ∀ u ∈ s, (s.filter fun v => adjacent u v = true).card ≥ s.card - k
instance (s : Finset (Fin 4)) (k : Nat) : Decidable (plex s k) := by
  unfold plex
  infer_instance

def maximalDefective (s : Finset (Fin 4)) (k : Nat) : Prop :=
  defective s k ∧ ∀ v : Fin 4, v ∉ s → ¬ defective (insert v s) k
instance (s : Finset (Fin 4)) (k : Nat) : Decidable (maximalDefective s k) := by
  unfold maximalDefective
  infer_instance

def maximalPlex (s : Finset (Fin 4)) (k : Nat) : Prop :=
  plex s k ∧ ∀ v : Fin 4, v ∉ s → ¬ plex (insert v s) k
instance (s : Finset (Fin 4)) (k : Nat) : Decidable (maximalPlex s k) := by
  unfold maximalPlex
  infer_instance

def all : Finset (Fin 4) := Finset.univ
def triple (v : Fin 4) : Finset (Fin 4) := all.erase v

theorem all_is_maximal_two_plex : maximalPlex all 2 := by decide
#print axioms Run44C4.all_is_maximal_two_plex

theorem all_not_one_defective : ¬ defective all 1 := by decide
#print axioms Run44C4.all_not_one_defective

theorem every_triple_is_maximal_one_defective :
    ∀ v : Fin 4, maximalDefective (triple v) 1 := by decide
#print axioms Run44C4.every_triple_is_maximal_one_defective

theorem every_triple_not_maximal_two_plex :
    ∀ v : Fin 4, ¬ maximalPlex (triple v) 2 := by decide
#print axioms Run44C4.every_triple_not_maximal_two_plex

end Run44C4
