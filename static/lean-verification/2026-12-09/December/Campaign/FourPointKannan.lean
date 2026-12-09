import Mathlib.Basic.Real.Basic
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Linarith
import Mathlib.Tactic.Positivity
import Mathlib.Tactic.Ring

namespace FourPointKannan
noncomputable section

def T (x : ℝ) : ℝ := if x = 0 then 1 else 0
def residual (x : ℝ) := |x - T x|
def orbit : ℕ → ℝ → ℝ
  | 0, x => x
  | n+1, x => T (orbit n x)

theorem preserves_interval (x : ℝ) : 0 ≤ T x ∧ T x ≤ 1 := by
  by_cases h : x = 0 <;> norm_num [T, h]

theorem no_fixed_point (x : ℝ) : T x ≠ x := by
  by_cases h : x = 0 <;> simp_all [T, Ne.symm]

theorem four_point_bound (a b c d : ℝ) :
    |T a-T b| + |T a-T c| + |T a-T d| + |T b-T c| + |T b-T d| + |T c-T d|
      ≤ 3*(residual a + residual b + residual c + residual d) := by
  have ha : T a ≤ residual a := by by_cases h : a = 0 <;> simp [residual,T,h]
  have hb : T b ≤ residual b := by by_cases h : b = 0 <;> simp [residual,T,h]
  have hc : T c ≤ residual c := by by_cases h : c = 0 <;> simp [residual,T,h]
  have hd : T d ≤ residual d := by by_cases h : d = 0 <;> simp [residual,T,h]
  have pair (x y : ℝ) : |T x - T y| ≤ T x + T y := by
    rw [abs_le]
    have hx := (preserves_interval x).1
    have hy := (preserves_interval y).1
    constructor <;> linarith
  linarith [pair a b, pair a c, pair a d, pair b c, pair b d, pair c d]

theorem arbitrary_small_residual (ε : ℝ) (hε : 0 < ε) :
    ∃ x : ℝ, 0 ≤ x ∧ x ≤ 1 ∧ residual x < ε := by
  let x := min (1/2 : ℝ) (ε/2)
  have hx : 0 < x := lt_min (by norm_num) (by linarith)
  have hl : x ≤ 1/2 := min_le_left _ _
  have hr : x ≤ ε/2 := min_le_right _ _
  refine ⟨x,hx.le,by linarith,?_⟩
  simpa [residual,T,ne_of_gt hx,abs_of_pos hx] using (show x < ε by linarith)

theorem consecutive_positive_iterates (x : ℝ) (n : ℕ) :
    |orbit (n+2) x - orbit (n+1) x| = 1 := by
  change |T (T (orbit n x)) - T (orbit n x)| = 1
  by_cases h : orbit n x = 0 <;> norm_num [T,h]

theorem joint_limit_premise_impossible (u : ℕ → ℝ) (L : ℝ) :
    ¬ (∀ ε : ℝ, 0 < ε → ∃ N : ℕ, ∀ k n : ℕ, N ≤ k → N ≤ n →
      |orbit k (u n) - L| < ε) := by
  intro h
  obtain ⟨N,hN⟩ := h (1/3) (by norm_num)
  have h1 := hN (N+1) N (by omega) (by omega)
  have h2 := hN (N+2) N (by omega) (by omega)
  have hd := consecutive_positive_iterates (u N) N
  apply (show ¬ (|orbit (N+2) (u N)-orbit (N+1) (u N)| < 1) by rw [hd]; exact lt_irrefl _)
  rw [abs_lt] at h1 h2 ⊢
  constructor <;> linarith [h1.1,h1.2,h2.1,h2.2]

#print axioms FourPointKannan.preserves_interval
#print axioms FourPointKannan.no_fixed_point
#print axioms FourPointKannan.four_point_bound
#print axioms FourPointKannan.arbitrary_small_residual
#print axioms FourPointKannan.consecutive_positive_iterates
#print axioms FourPointKannan.joint_limit_premise_impossible
end
end FourPointKannan


