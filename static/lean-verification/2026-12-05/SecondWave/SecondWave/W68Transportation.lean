import Mathlib.Data.Fin.Basic
import Mathlib.Data.Fintype.Fin
import Mathlib.Data.Finset.Card
import Mathlib.Algebra.BigOperators.Group.Finset.Basic
import Mathlib.Algebra.BigOperators.Fin
import Mathlib.Basic.Real.Basic
import Mathlib.Combinatorics.SimpleGraph.Acyclic
import Mathlib.Combinatorics.SimpleGraph.Hasse
import Mathlib.Tactic.FinCases
import Mathlib.Tactic.Linarith
import Mathlib.Tactic.NormNum

/-!
TA-2026-033, claim c1; Proposition 5. A negative reduced-cost rectangular loop
has θ*=0 because one basic minus cell is zero, so the prescribed update leaves
the objective unchanged. This certifies failure of strict decrease only; it
makes no cycling or nontermination claim.
-/
namespace AsStatedLean.SecondWave.W68
noncomputable section
open scoped BigOperators

abbrev Row := Fin 2
abbrev Col := Fin 3
abbrev Tableau := Row → Col → ℝ
abbrev PathVertex := Fin 5

def supply (_i : Row) : ℝ := 1
def demand (j : Col) : ℝ := if j.val = 0 then 1 else 1 / 2

def allocation : Tableau := fun i j =>
  if i.val = 0 then (if j.val = 0 then 1 else 0)
  else if j.val = 0 then 0 else 1 / 2

def cost : Tableau := fun i j =>
  if i.val = 0 then 1 else if j.val = 0 then 2 else if j.val = 1 then 1 else 3

def rowTotal (x : Tableau) (i : Row) : ℝ := ∑ j : Col, x i j
def colTotal (x : Tableau) (j : Col) : ℝ := ∑ i : Row, x i j
def objective (x : Tableau) : ℝ := ∑ i : Row, ∑ j : Col, cost i j * x i j

def basisCells : Finset (Row × Col) :=
  {((0 : Row), (0 : Col)), ((0 : Row), (1 : Col)),
   ((1 : Row), (1 : Col)), ((1 : Row), (2 : Col))}

def loopCorners : List (Row × Col) :=
  [((0 : Row), (2 : Col)), ((1 : Row), (2 : Col)),
   ((1 : Row), (1 : Col)), ((0 : Row), (1 : Col))]

def sharesRowOrColumn (e f : Row × Col) : Prop := e.1 = f.1 ∨ e.2 = f.2

/-- Alternating `+,-,+,-` signs for 13,23,22,12. -/
def loopSign (i : Row) (j : Col) : ℝ :=
  if i.val = 0 then (if j.val = 2 then 1 else if j.val = 1 then -1 else 0)
  else if j.val = 2 then -1 else if j.val = 1 then 1 else 0

def thetaStar : ℝ := min (allocation 1 2) (allocation 0 1)

def updatedAllocation : Tableau := fun i j =>
  allocation i j + thetaStar * loopSign i j

lemma allocation_rows_balance :
    (∀ i : Row, rowTotal allocation i = supply i) := by
  intro i
  fin_cases i <;> norm_num [rowTotal, allocation, supply, Fin.sum_univ_succ]

lemma allocation_columns_balance :
    (∀ j : Col, colTotal allocation j = demand j) := by
  intro j
  fin_cases j <;> norm_num [colTotal, allocation, demand, Fin.sum_univ_succ]

lemma allocation_nonnegative : ∀ i j, 0 ≤ allocation i j := by
  intro i j
  fin_cases i <;> fin_cases j <;> norm_num [allocation]

theorem tableau_is_feasible :
    (∀ i, rowTotal allocation i = supply i) ∧
    (∀ j, colTotal allocation j = demand j) ∧
    (∀ i j, 0 ≤ allocation i j) :=
  ⟨allocation_rows_balance, allocation_columns_balance, allocation_nonnegative⟩

lemma allocation_values :
    allocation 0 0 = 1 ∧ allocation 0 1 = 0 ∧ allocation 0 2 = 0 ∧
    allocation 1 0 = 0 ∧ allocation 1 1 = 1 / 2 ∧ allocation 1 2 = 1 / 2 := by
  norm_num [allocation]

lemma basis_has_four_cells : basisCells.card = 4 := by
  decide

lemma basic_zero_cell_is_permitted :
    ((0 : Row), (1 : Col)) ∈ basisCells ∧ allocation 0 1 = 0 := by
  norm_num [basisCells, allocation]

def rowVertex (i : Row) : PathVertex := if i.val = 0 then 1 else 3
def columnVertex (j : Col) : PathVertex :=
  if j.val = 0 then 0 else if j.val = 1 then 2 else 4

def pathEdge (i : Row) (j : Col) : PathVertex × PathVertex :=
  (min (rowVertex i) (columnVertex j), max (rowVertex i) (columnVertex j))

def basisPathEdges : Finset (PathVertex × PathVertex) :=
  basisCells.image (fun e => pathEdge e.1 e.2)

def fourPathEdges : Finset (PathVertex × PathVertex) :=
  {((0 : PathVertex), (1 : PathVertex)), ((1 : PathVertex), (2 : PathVertex)),
   ((2 : PathVertex), (3 : PathVertex)), ((3 : PathVertex), (4 : PathVertex))}

lemma basis_maps_to_path_edges : basisPathEdges = fourPathEdges := by
  norm_num [basisPathEdges, fourPathEdges, basisCells, pathEdge, rowVertex, columnVertex]

def completedBasisGraph : SimpleGraph PathVertex := SimpleGraph.pathGraph 5

theorem completed_basis_is_a_spanning_tree :
    completedBasisGraph.IsTree ∧ basisPathEdges = fourPathEdges := by
  constructor
  · exact SimpleGraph.isTree_pathGraph_add_one 4
  · exact basis_maps_to_path_edges

lemma path_edges_are_adjacent :
    completedBasisGraph.Adj 0 1 ∧ completedBasisGraph.Adj 1 2 ∧
    completedBasisGraph.Adj 2 3 ∧ completedBasisGraph.Adj 3 4 := by
  norm_num [completedBasisGraph, SimpleGraph.pathGraph_adj]

theorem basis_graph_adjacency_exact (u v : PathVertex) :
    completedBasisGraph.Adj u v ↔ (min u v, max u v) ∈ basisPathEdges := by
  rw [basis_maps_to_path_edges]
  fin_cases u <;> fin_cases v <;>
    norm_num [completedBasisGraph, SimpleGraph.pathGraph_adj, fourPathEdges]

theorem allocation_supported_on_basis (i : Row) (j : Col) :
    (i, j) ∉ basisCells → allocation i j = 0 := by
  fin_cases i <;> fin_cases j <;> norm_num [basisCells, allocation]

lemma basis_cells_are_exact :
    ((0 : Row), (0 : Col)) ∈ basisCells ∧ ((0 : Row), (1 : Col)) ∈ basisCells ∧
    ((1 : Row), (1 : Col)) ∈ basisCells ∧ ((1 : Row), (2 : Col)) ∈ basisCells := by
  norm_num [basisCells]

lemma entering_cell_is_nonbasic : ((0 : Row), (2 : Col)) ∉ basisCells := by
  norm_num [basisCells]

lemma loop_is_admissible_alternating_cycle :
    loopCorners.Nodup ∧
    sharesRowOrColumn ((0 : Row), (2 : Col)) ((1 : Row), (2 : Col)) ∧
    sharesRowOrColumn ((1 : Row), (2 : Col)) ((1 : Row), (1 : Col)) ∧
    sharesRowOrColumn ((1 : Row), (1 : Col)) ((0 : Row), (1 : Col)) ∧
    sharesRowOrColumn ((0 : Row), (1 : Col)) ((0 : Row), (2 : Col)) ∧
    loopSign 0 2 = 1 ∧ loopSign 1 2 = -1 ∧
    loopSign 1 1 = 1 ∧ loopSign 0 1 = -1 := by
  norm_num [loopCorners, sharesRowOrColumn, loopSign]

theorem specific_loop_has_exact_minus_positions (i : Row) (j : Col) :
    loopSign i j = -1 ↔ (i = 1 ∧ j = 2) ∨ (i = 0 ∧ j = 1) := by
  fin_cases i <;> fin_cases j <;> norm_num [loopSign]

def reducedCost : ℝ :=
  cost 0 2 - cost 1 2 + cost 1 1 - cost 0 1

theorem loop_has_negative_reduced_cost : reducedCost = -2 := by
  norm_num [reducedCost, cost]

lemma prescribed_theta_is_zero : thetaStar = 0 := by
  norm_num [thetaStar, allocation]

theorem prescribed_update_is_unchanged : updatedAllocation = allocation := by
  funext i
  funext j
  simp [updatedAllocation, prescribed_theta_is_zero]

theorem original_objective_is_three : objective allocation = 3 := by
  norm_num [objective, cost, allocation, Fin.sum_univ_succ]

theorem updated_objective_is_three : objective updatedAllocation = 3 := by
  rw [prescribed_update_is_unchanged]
  exact original_objective_is_three

theorem proposition5_strict_decrease_fails :
    reducedCost < 0 ∧ thetaStar = 0 ∧
    objective updatedAllocation = objective allocation := by
  rw [loop_has_negative_reduced_cost, prescribed_theta_is_zero,
    updated_objective_is_three, original_objective_is_three]
  norm_num

#print axioms tableau_is_feasible
#print axioms completed_basis_is_a_spanning_tree
#print axioms basis_graph_adjacency_exact
#print axioms allocation_supported_on_basis
#print axioms loop_is_admissible_alternating_cycle
#print axioms specific_loop_has_exact_minus_positions
#print axioms proposition5_strict_decrease_fails

end
end W68

/-!
Supplementary source-positive result: a feasible 2×2 transportation tableau remains
feasible after the Proposition 1 loop update when its minimum minus entry is
strictly positive. This is a specialization of Proposition 1 and is separate
from the Proposition 5 zero-step counterexample above.
-/
namespace W68Positive
noncomputable section

abbrev Tableau := Fin 2 → Fin 2 → ℝ

def Feasible (x : Tableau) (s d : Fin 2 → ℝ) : Prop :=
  (∀ i j, 0 ≤ x i j) ∧
  (∀ i, x i 0 + x i 1 = s i) ∧
  (∀ j, x 0 j + x 1 j = d j)

def step (x : Tableau) : ℝ := min (x 0 1) (x 1 0)

def update (x : Tableau) (t : ℝ) : Tableau :=
  fun i j => if i = j then x i j + t else x i j - t

theorem proposition_one_rectangle (x : Tableau) (s d : Fin 2 → ℝ)
    (hx : Feasible x s d) (ht : 0 < step x) : Feasible (update x (step x)) s d := by
  rcases hx with ⟨hn, hr, hc⟩
  have h01 : step x ≤ x 0 1 := min_le_left _ _
  have h10 : step x ≤ x 1 0 := min_le_right _ _
  constructor
  · intro i j
    fin_cases i <;> fin_cases j <;> norm_num [update] <;>
      linarith [hn 0 0, hn 1 1]
  constructor
  · intro i
    fin_cases i <;> norm_num [update] <;> linarith [hr 0, hr 1]
  · intro j
    fin_cases j <;> norm_num [update] <;> linarith [hc 0, hc 1]

#print axioms proposition_one_rectangle

def exampleAllocation : Tableau := fun i j =>
  if i.val = 0 then if j.val = 0 then 0 else 1
  else if j.val = 0 then 2 else 3
def exampleSupply (i : Fin 2) : ℝ := if i.val = 0 then 1 else 5
def exampleDemand (j : Fin 2) : ℝ := if j.val = 0 then 2 else 4

lemma example_feasible : Feasible exampleAllocation exampleSupply exampleDemand := by
  unfold Feasible
  constructor
  · intro i j
    fin_cases i <;> fin_cases j <;> norm_num [exampleAllocation]
  constructor
  · intro i
    fin_cases i <;> norm_num [exampleAllocation, exampleSupply]
  · intro j
    fin_cases j <;> norm_num [exampleAllocation, exampleDemand]

lemma example_step : step exampleAllocation = 1 := by
  norm_num [step, exampleAllocation]

theorem proposition_one_positive_step_example :
    Feasible (update exampleAllocation (step exampleAllocation))
      exampleSupply exampleDemand ∧
    update exampleAllocation (step exampleAllocation) =
      (fun i j => if i.val = 0 then if j.val = 0 then 1 else 0
        else if j.val = 0 then 1 else 4) := by
  constructor
  · apply proposition_one_rectangle
    · exact example_feasible
    · rw [example_step]
      norm_num
  · funext i
    funext j
    fin_cases i <;> fin_cases j <;>
      norm_num [update, exampleAllocation, step]

#print axioms proposition_one_positive_step_example

end
end W68Positive
