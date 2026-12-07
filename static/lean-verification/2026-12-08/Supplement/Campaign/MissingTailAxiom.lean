import Mathlib.Analysis.SpecialFunctions.Log.Basic
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Linarith

namespace MissingTailAxiom

noncomputable section

def phi (x y z : Bool) : ℝ := if (x,y,z) = (false,false,false) then 2 else 1
def xi (x y z : Bool) : ℝ := if (x,y,z) = (false,false,false) then 1 else 2
def close (x y : Bool) : ℝ := if x=y then 1 else 1/2
def fuzzy (x y : Bool) (t : ℝ) : ℝ := if 0 < t then close x y else 0

lemma fuzzy_positive {x y : Bool} {t : ℝ} (ht : 0<t) :
    fuzzy x y t = close x y := by simp [fuzzy,ht]

def sourceCauchy (u : ℕ → Bool) : Prop :=
  ∀ e : ℝ, 0 < e → e < 1 → ∀ t > (0 : ℝ), ∃ N : ℕ,
    ∀ n m : ℕ, N ≤ n → N ≤ m → 1-e < fuzzy (u n) (u m) t
def sourceLimit (u : ℕ → Bool) (x : Bool) : Prop :=
  ∀ e : ℝ, 0 < e → e < 1 → ∀ t > (0 : ℝ), ∃ N : ℕ,
    ∀ n : ℕ, N ≤ n → 1-e < fuzzy (u n) x t

theorem two_points_violate_tail_free_lemma :
    (∀ x y z, 1 ≤ phi x y z ∧ 1 ≤ xi x y z) ∧
    phi false false false > xi false false false ∧ phi true true true < xi true true true ∧
    (∀ x y, fuzzy x y 0 = 0) ∧
    (∀ x y t, 0 < t → (0 < fuzzy x y t ∧ fuzzy x y t ≤ 1 ∧
      (fuzzy x y t = 1 ↔ x = y) ∧ fuzzy x y t = fuzzy y x t)) ∧
    (∀ x y, ContinuousOn (fuzzy x y) (Set.Ioi 0)) ∧
    (∀ x y z t s, 0 < t → 0 < s →
      min (fuzzy x y (t/phi x y z)) (fuzzy y z (s/xi x y z)) ≤ fuzzy x z (t+s)) ∧
    (∀ u, sourceCauchy u → ∃ x, sourceLimit u x) ∧
    (∀ k t : ℝ, 0 < k → k < 1 → 0 < t →
      fuzzy false true (t/k) ≤ fuzzy false true t) ∧ false ≠ true := by
  have ctrl : ∀ x y z, 1 ≤ phi x y z ∧ 1 ≤ xi x y z := by
    intro x y z
    cases x <;> cases y <;> cases z <;> norm_num [phi,xi]
  refine ⟨ctrl,by norm_num [phi,xi],by norm_num [phi,xi],fun x y => by simp [fuzzy],?_,
    ?_,?_,?_,?_,by decide⟩
  · intro x y t ht
    rw [fuzzy_positive ht,fuzzy_positive ht]
    cases x <;> cases y <;> norm_num [close]
  · intro x y
    exact continuousOn_const.congr (fun t ht => fuzzy_positive ht)
  · intro x y z t s ht hs
    have hphi : 0 < phi x y z := lt_of_lt_of_le zero_lt_one (ctrl x y z).1
    have hxi : 0 < xi x y z := lt_of_lt_of_le zero_lt_one (ctrl x y z).2
    rw [fuzzy_positive (div_pos ht hphi),fuzzy_positive (div_pos hs hxi),
      fuzzy_positive (add_pos ht hs)]
    cases x <;> cases y <;> cases z <;> norm_num [close]
  · intro u hu
    obtain ⟨N,hN⟩ := hu (1/2) (by norm_num) (by norm_num) 1 zero_lt_one
    refine ⟨u N,fun e he _ t ht => ⟨N,fun n hn => ?_⟩⟩
    have h := hN n N hn le_rfl
    rw [fuzzy_positive zero_lt_one] at h
    have same : u n = u N := by
      by_contra hne
      norm_num [close,hne] at h
    rw [fuzzy_positive ht]
    simp [close,same,he]
  · intro k t hk _ ht
    rw [fuzzy_positive (div_pos ht hk),fuzzy_positive ht]

end

end MissingTailAxiom

#print axioms MissingTailAxiom.fuzzy_positive
#print axioms MissingTailAxiom.two_points_violate_tail_free_lemma
