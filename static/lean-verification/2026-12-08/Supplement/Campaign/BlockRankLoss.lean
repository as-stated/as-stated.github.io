import Mathlib.Analysis.SpecialFunctions.Log.Basic
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Linarith
import Mathlib.Tactic.FinCases
import Mathlib.Algebra.BigOperators.Fin

namespace BlockRankLoss

noncomputable section

def e (i j : Fin 3) : ℚ := if i = j then 1 else 0
def mat (i j : Fin 3) : ℚ := e i j + e i 1 * e j 0
def inverse (i j : Fin 3) : ℚ := e i j - e i 1 * e j 0
def rhs (column : Bool) (i : Fin 3) : ℚ := e i 0 + if column then e i 2 else 0
def start (column : Bool) (i : Fin 3) : ℚ := if column then e i 2 else 0
def resid (column : Bool) (i : Fin 3) : ℚ :=
  rhs column i - ∑ j, mat i j * start column j
def inner (x y : Fin 3 → ℚ) := ∑ i, x i * y i
def remainder (i : Fin 3) :=
  resid true i - resid false i * inner (resid false) (resid true)

theorem admissible_initialization_breaks_full_width_normalization :
    (∀ i j, (∑ k, mat i k * inverse k j) = e i j) ∧
    mat 1 0 ≠ mat 0 1 ∧
    (∀ a b : ℚ, (∀ i, a * rhs false i + b * rhs true i = 0) → a = 0 ∧ b = 0) ∧
    inner (resid false) (resid false) = 1 ∧
    (∀ i, remainder i = 0) ∧ inner remainder remainder = 0 := by
  refine ⟨?_,?_,?_,?_,?_,?_⟩
  · intro i j
    fin_cases i <;> fin_cases j <;> norm_num [mat,inverse,e,Fin.sum_univ_succ]
  · norm_num [mat,e]
  · intro a b h
    have h0 := h 0
    have h2 := h 2
    norm_num [rhs,e] at h0 h2
    exact ⟨by linarith,by linarith⟩
  · norm_num [inner,resid,rhs,start,mat,e,Fin.sum_univ_succ]
  · intro i
    fin_cases i <;> norm_num [remainder,inner,resid,rhs,start,mat,e,Fin.sum_univ_succ]
  · norm_num [remainder,inner,resid,rhs,start,mat,e,Fin.sum_univ_succ]

def matSecond (i j : Fin 3) : ℚ := e i j + e i 2 * e j 0
def inverseSecond (i j : Fin 3) : ℚ := e i j - e i 2 * e j 0
def newQ (col : Fin 2) (i : Fin 3) : ℚ := if col=0 then e i 0 else e i 1
def image (col : Fin 2) (i : Fin 3) : ℚ := ∑ j, matSecond i j * newQ col j
def projected (col : Fin 2) (i : Fin 3) : ℚ :=
  image col i - (∑ k, newQ k i * inner (newQ k) (image col))

theorem full_rank_start_can_lose_width_at_line_nine :
    (∀ i j, (∑ k, matSecond i k * inverseSecond k j) = e i j) ∧
    matSecond 2 0 ≠ matSecond 0 2 ∧
    inner (newQ 0) (newQ 0) = 1 ∧ inner (newQ 1) (newQ 1) = 1 ∧
    inner (newQ 0) (newQ 1) = 0 ∧
    (∀ i, projected 0 i = e i 2 ∧ projected 1 i = 0) ∧
    inner (projected 1) (projected 1) = 0 := by
  refine ⟨?_,?_,?_,?_,?_,?_,?_⟩
  · intro i j
    fin_cases i <;> fin_cases j <;> norm_num [matSecond,inverseSecond,e,Fin.sum_univ_succ]
  · norm_num [matSecond,e]
  · norm_num [inner,newQ,e,Fin.sum_univ_succ]
  · norm_num [inner,newQ,e,Fin.sum_univ_succ]
  · norm_num [inner,newQ,e,Fin.sum_univ_succ]
  · intro i
    fin_cases i <;> norm_num [projected,image,newQ,matSecond,inner,e,Fin.sum_univ_succ]
  · norm_num [projected,image,newQ,matSecond,inner,e,Fin.sum_univ_succ]

end

end BlockRankLoss

#print axioms BlockRankLoss.admissible_initialization_breaks_full_width_normalization

#print axioms BlockRankLoss.full_rank_start_can_lose_width_at_line_nine
