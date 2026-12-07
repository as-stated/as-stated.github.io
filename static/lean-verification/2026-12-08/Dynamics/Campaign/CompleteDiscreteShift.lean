import Mathlib.Analysis.SpecialFunctions.Log.Basic
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Linarith

namespace CompleteDiscreteShift

noncomputable section

def amplitude (n : ℕ) : ℝ := 1 / ((n : ℝ)+1)
def distance (n m : ℕ) : ℝ := if n = m then 0 else 1 + |amplitude n - amplitude m|

lemma distance_self (n : ℕ) : distance n n = 0 := by simp [distance]
lemma gap {n m : ℕ} (h : n ≠ m) : 1 ≤ distance n m := by
  simp [distance,h,abs_nonneg]
lemma triangle (n m k : ℕ) : distance n k ≤ distance n m + distance m k := by
  by_cases hnm : n = m
  · subst m
    simp [distance_self]
  by_cases hmk : m = k
  · subst k
    simp [distance_self]
  by_cases hnk : n = k
  · subst k
    linarith [gap hnm,gap hmk,distance_self n]
  · simp [distance,hnm,hmk,hnk]
    linarith [abs_sub_le (amplitude n) (amplitude m) (amplitude k)]

lemma amplitude_bounds (n : ℕ) : 0 < amplitude n ∧ amplitude n ≤ 1 := by
  unfold amplitude
  refine ⟨by positivity,?_⟩
  apply (div_le_iff₀ (by positivity)).2
  linarith [Nat.cast_nonneg (α := ℝ) n]

lemma distance_bounded (n m : ℕ) : distance n m ≤ 2 := by
  by_cases h : n=m
  · subst m
    norm_num [distance_self]
  simp [distance,h]
  have h1 := amplitude_bounds n
  have h2 := amplitude_bounds m
  have hab : |amplitude n - amplitude m| ≤ 1 := abs_le.mpr ⟨by linarith,by linarith⟩
  linarith

lemma shift_strict {n m : ℕ} (hnm : n < m) : distance (n+1) (m+1) < distance n m := by
  have hn' : (n : ℝ) < (m : ℝ) := by exact_mod_cast hnm
  have hn : 0 ≤ (n : ℝ) := Nat.cast_nonneg _
  have hm : 0 ≤ (m : ℝ) := Nat.cast_nonneg _
  have ordered : ∀ a b : ℝ, 0 ≤ a → a ≤ b → 0 ≤ 1/(a+1)-1/(b+1) := by
    intro a b ha hab
    have hb : 0 ≤ b := le_trans ha hab
    have hdiv := (div_le_div_iff₀ (show 0 < b+1 by linarith) (show 0 < a+1 by linarith)).2
      (show 1*(a+1) ≤ 1*(b+1) by linarith)
    linarith
  have huv : 0 < (n:ℝ)+1 := by linarith
  have hvw : 0 < (m:ℝ)+1 := by linarith
  have hux : 0 < (n:ℝ)+2 := by linarith
  have hvx : 0 < (m:ℝ)+2 := by linarith
  have hprod : ((n:ℝ)+1)*((m:ℝ)+1) < ((n:ℝ)+2)*((m:ℝ)+2) := by nlinarith
  have formula : ∀ a b : ℝ, 0 < a → 0 < b → 1/a - 1/b = (b-a)/(a*b) := by
    intro a b ha hb
    field_simp
  have numerator : (m : ℝ)+2-((n:ℝ)+2) = (m:ℝ)+1-((n:ℝ)+1) := by ring
  simp only [distance,ite_eq_right (Nat.ne_of_lt hnm),ite_eq_right (show n+1 ≠ m+1 by omega),
    amplitude,Nat.cast_add,Nat.cast_one]
  rw [abs_of_nonneg (ordered _ _ (by linarith) (by linarith)),
    abs_of_nonneg (ordered _ _ hn (by linarith))]
  have firstDenom : (n:ℝ)+1+1 = (n:ℝ)+2 := by ring
  have secondDenom : (m:ℝ)+1+1 = (m:ℝ)+2 := by ring
  rw [firstDenom,secondDenom,formula _ _ hux hvx,formula _ _ huv hvw,numerator]
  gcongr; linarith

theorem complete_bounded_strictly_nonexpansive_shift_has_no_fixed_point :
    (∀ n, distance n n = 0) ∧
    (∀ n m, distance n m = distance m n) ∧
    (∀ n m k, distance n k ≤ distance n m + distance m k) ∧
    (∀ n m, n ≠ m → 1 ≤ distance n m) ∧
    (∀ n m, distance n m ≤ 2) ∧
    (∀ u : ℕ → ℕ, (∀ ε > (0 : ℝ), ∃ N : ℕ, ∀ n m, N ≤ n → N ≤ m →
      distance (u n) (u m) < ε) → ∃ a N, ∀ n ≥ N, u n = a) ∧
    (∀ n m, n ≠ m → distance (n+1) (m+1) < distance n m) ∧
    (∀ n : ℕ, n+1 ≠ n) := by
  have sym : ∀ n m, distance n m = distance m n := by
    intro n m
    by_cases h : n=m
    · subst m
      rfl
    · simp only [distance,ite_eq_right h,ite_eq_right (Ne.symm h),abs_sub_comm]
  refine ⟨distance_self,sym,triangle,fun _ _ => gap,distance_bounded,?_,?_,by omega⟩
  · intro u hu
    obtain ⟨N,hN⟩ := hu 1 zero_lt_one
    refine ⟨u N,N,fun n hn => ?_⟩
    by_contra h
    linarith [hN n N hn le_rfl,gap h]
  · intro n m h
    rcases lt_or_gt_of_ne h with hl | hl
    · exact shift_strict hl
    · rw [sym (n+1),sym n]
      exact shift_strict hl

def extendedAmplitude : Option ℕ → ℝ
  | none => 0
  | some n => amplitude n

def extendedDistance (a b : Option ℕ) : ℝ :=
  if a=b then 0 else 1+|extendedAmplitude a-extendedAmplitude b|

def shiftWithFixed (a : Option ℕ) : Option ℕ := a.map (· + 1)

lemma extendedGap {a b : Option ℕ} (h : a ≠ b) : 1 ≤ extendedDistance a b := by
  simp [extendedDistance,h,abs_nonneg]

lemma extendedStrict {a b : Option ℕ} (h : a ≠ b) :
    extendedDistance (shiftWithFixed a) (shiftWithFixed b) < extendedDistance a b := by
  have hdec (n : ℕ) : amplitude (n+1) < amplitude n := by
    unfold amplitude
    apply (div_lt_div_iff₀ (by positivity) (by positivity)).mpr
    push_cast
    linarith
  have hsym (x y : Option ℕ) : extendedDistance x y = extendedDistance y x := by
    by_cases e : x=y
    · subst y
      rfl
    · simp only [extendedDistance,ite_eq_right e,ite_eq_right (Ne.symm e),abs_sub_comm]
  cases a with
  | none =>
    cases b with
    | none => contradiction
    | some b =>
      simp [shiftWithFixed,extendedDistance,extendedAmplitude,abs_of_neg
        (show -amplitude b < 0 by linarith [(amplitude_bounds b).1]),
        abs_of_neg (show -amplitude (b+1) < 0 by linarith [(amplitude_bounds (b+1)).1])]
      exact hdec b
  | some a =>
    cases b with
    | none =>
      rw [hsym (shiftWithFixed (some a)),hsym (some a)]
      simp [shiftWithFixed,extendedDistance,extendedAmplitude,abs_of_neg
        (show -amplitude a < 0 by linarith [(amplitude_bounds a).1]),
        abs_of_neg (show -amplitude (a+1) < 0 by linarith [(amplitude_bounds (a+1)).1])]
      exact hdec a
    | some b =>
      have hnm : a ≠ b := fun hh => h (congrArg some hh)
      have hnm' : a+1 ≠ b+1 := by omega
      have hh := complete_bounded_strictly_nonexpansive_shift_has_no_fixed_point.2.2.2.2.2.2.1 a b hnm
      simpa [shiftWithFixed,extendedDistance,extendedAmplitude,distance,hnm,hnm'] using hh

theorem fixed_point_does_not_restore_attraction :
    (∀ a, shiftWithFixed a = a ↔ a = none) ∧
    (∀ a b, a ≠ b → extendedDistance (shiftWithFixed a) (shiftWithFixed b) < extendedDistance a b) ∧
    (∀ n, shiftWithFixed (some n) = some (n+1)) ∧
    (∀ n, 1 ≤ extendedDistance (some n) none) ∧
    (∀ u : ℕ → Option ℕ, (∀ e > (0:ℝ), ∃ N : ℕ, ∀ n m, N ≤ n → N ≤ m →
      extendedDistance (u n) (u m) < e) → ∃ a N, ∀ n ≥ N, u n = a) := by
  refine ⟨?_,fun _ _ => extendedStrict,fun _ => rfl,fun n => extendedGap (by simp),?_⟩
  · intro a
    cases a <;> simp [shiftWithFixed]
  · intro u hu
    obtain ⟨N,hN⟩ := hu 1 zero_lt_one
    refine ⟨u N,N,fun n hn => ?_⟩
    by_contra h
    linarith [hN n N hn le_rfl,extendedGap h]

lemma extended_is_bounded_complete_metric_data :
    (∀ a : Option ℕ, extendedDistance a a = 0) ∧
    (∀ a b : Option ℕ, extendedDistance a b = extendedDistance b a) ∧
    (∀ a b c : Option ℕ, extendedDistance a c ≤ extendedDistance a b + extendedDistance b c) ∧
    (∀ a b : Option ℕ, extendedDistance a b ≤ 2) := by
  have hr : ∀ a : Option ℕ, 0 ≤ extendedAmplitude a ∧ extendedAmplitude a ≤ 1 := by
    intro a
    cases a with
    | none => norm_num [extendedAmplitude]
    | some n => exact ⟨(amplitude_bounds n).1.le,(amplitude_bounds n).2⟩
  have zero (a : Option ℕ) : extendedDistance a a = 0 := by simp [extendedDistance]
  refine ⟨zero,?_,?_,?_⟩
  · intro a b
    by_cases h : a=b
    · subst b
      rfl
    · simp only [extendedDistance,ite_eq_right h,ite_eq_right (Ne.symm h),abs_sub_comm]
  · intro a b c
    by_cases hab : a=b
    · subst b
      simp [zero]
    by_cases hbc : b=c
    · subst c
      simp [zero]
    by_cases hac : a=c
    · subst c
      linarith [extendedGap hab,extendedGap hbc,zero a]
    · simp only [extendedDistance,ite_eq_right hab,ite_eq_right hbc,ite_eq_right hac]
      linarith [abs_sub_le (extendedAmplitude a) (extendedAmplitude b) (extendedAmplitude c)]
  · intro a b
    by_cases h : a=b
    · subst b
      norm_num [zero]
    have hl := hr a
    have hu := hr b
    have hAbs : |extendedAmplitude a-extendedAmplitude b| ≤ 1 := abs_le.mpr ⟨by linarith,by linarith⟩
    simp only [extendedDistance,ite_eq_right h]
    linarith

end

end CompleteDiscreteShift

#print axioms CompleteDiscreteShift.distance_self
#print axioms CompleteDiscreteShift.gap
#print axioms CompleteDiscreteShift.triangle
#print axioms CompleteDiscreteShift.amplitude_bounds
#print axioms CompleteDiscreteShift.distance_bounded
#print axioms CompleteDiscreteShift.shift_strict
#print axioms CompleteDiscreteShift.complete_bounded_strictly_nonexpansive_shift_has_no_fixed_point

#print axioms CompleteDiscreteShift.extendedGap
#print axioms CompleteDiscreteShift.extendedStrict
#print axioms CompleteDiscreteShift.fixed_point_does_not_restore_attraction

#print axioms CompleteDiscreteShift.extended_is_bounded_complete_metric_data
