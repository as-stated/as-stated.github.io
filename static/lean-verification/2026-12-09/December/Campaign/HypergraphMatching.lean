import Mathlib.Tactic.FinCases
import Mathlib.Data.Fintype.Basic

namespace HypergraphMatching

def edge (rank : Nat) (i : Fin 3) : List Nat :=
  if i.val = 0 then List.range rank
  else if i.val = 1 then (List.range rank).map (· + rank)
  else [0, rank]

def disjoint (a b : List Nat) : Bool := a.all (fun v => !b.contains v)

-- Enumerate every subset of the three named edges.
def selection (mask : Fin 8) : List (Fin 3) :=
  [0, 1, 2].filter (fun i => mask.val.testBit i.val)

def feasible (rank : Nat) (mask : Fin 8) : Bool :=
  let chosen := selection mask
  chosen.all (fun i => chosen.all (fun j => i == j || disjoint (edge rank i) (edge rank j)))

def score (rank offset : Nat) (mask : Fin 8) : Int :=
  ((selection mask).map (fun i => (offset : Int) - (edge rank i).length)).sum

theorem rank_three_optima :
    feasible 3 3 = true ∧ (selection 3).length = 2 ∧
    feasible 3 4 = true ∧ (selection 4).length = 1 ∧
    ∀ mask : Fin 8, feasible 3 mask = true →
      (selection mask).length ≤ 2 ∧ (mask ≠ 4 → score 3 3 mask < score 3 3 4) := by
  refine ⟨rfl, rfl, rfl, rfl, ?_⟩
  intro mask
  fin_cases mask <;> decide

theorem positive_offset_rank_four_optima :
    feasible 4 3 = true ∧ (selection 3).length = 2 ∧
    feasible 4 4 = true ∧ (selection 4).length = 1 ∧
    ∀ mask : Fin 8, feasible 4 mask = true →
      (selection mask).length ≤ 2 ∧ (mask ≠ 4 → score 4 5 mask < score 4 5 4) := by
  refine ⟨rfl, rfl, rfl, rfl, ?_⟩
  intro mask
  fin_cases mask <;> decide

#print axioms HypergraphMatching.rank_three_optima
#print axioms HypergraphMatching.positive_offset_rank_four_optima
end HypergraphMatching




