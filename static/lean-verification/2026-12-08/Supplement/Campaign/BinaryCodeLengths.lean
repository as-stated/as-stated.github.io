import Mathlib.Analysis.SpecialFunctions.Log.Basic
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Linarith
import Mathlib.Tactic.FinCases
import Mathlib.Algebra.BigOperators.Fin

namespace BinaryCodeLengthsFour

def kraft (a b c d : ℕ) :=
  0 < a ∧ 0 < b ∧ 0 < c ∧ 0 < d ∧
    (1/2 : ℚ)^a + (1/2)^b + (1/2)^c + (1/2)^d ≤ 1

lemma one_short {b c d : ℕ} (h : kraft 1 b c d) :
    2 ≤ b ∧ 2 ≤ c ∧ 2 ≤ d ∧ ((3 ≤ b ∧ 3 ≤ c) ∨ (3 ≤ b ∧ 3 ≤ d) ∨ (3 ≤ c ∧ 3 ≤ d)) := by
  rcases h with ⟨_,hb,hc,hd,hs⟩
  have pb : 0 < (1/2 : ℚ)^b := by positivity
  have pc : 0 < (1/2 : ℚ)^c := by positivity
  have pd : 0 < (1/2 : ℚ)^d := by positivity
  have b1 : b ≠ 1 := by intro h; rw [h] at hs; norm_num at hs; linarith only [hs,pc,pd]
  have c1 : c ≠ 1 := by intro h; rw [h] at hs; norm_num at hs; linarith only [hs,pb,pd]
  have d1 : d ≠ 1 := by intro h; rw [h] at hs; norm_num at hs; linarith only [hs,pb,pc]
  have bc : ¬ (b=2 ∧ c=2) := by
    rintro ⟨rfl,rfl⟩
    norm_num at hs
    linarith only [hs,pd]
  have bd : ¬ (b=2 ∧ d=2) := by
    rintro ⟨rfl,rfl⟩
    norm_num at hs
    linarith only [hs,pc]
  have cd : ¬ (c=2 ∧ d=2) := by
    rintro ⟨rfl,rfl⟩
    norm_num at hs
    linarith only [hs,pb]
  omega

lemma weight_bound_first (b c d : ℕ) (h : kraft 1 b c d)
    (p q r s : ℚ) (hp : p ≤ 34/100) (hq : 19/100 ≤ q)
    (hr : 19/100 ≤ r) (hs : 19/100 ≤ s) (hsum : p+q+r+s=1) :
    2 ≤ p+q*b+r*c+s*d := by
  obtain ⟨hb,hc,hd,hab⟩ := one_short h
  have qb : (2 : ℚ) ≤ b := by exact_mod_cast hb
  have qc : (2 : ℚ) ≤ c := by exact_mod_cast hc
  have qd : (2 : ℚ) ≤ d := by exact_mod_cast hd
  have nb : q*2 ≤ q*b := mul_le_mul_of_nonneg_left qb (show 0 ≤ q by linarith)
  have nc : r*2 ≤ r*c := mul_le_mul_of_nonneg_left qc (show 0 ≤ r by linarith)
  have nd : s*2 ≤ s*d := mul_le_mul_of_nonneg_left qd (show 0 ≤ s by linarith)
  rcases hab with hbc | hbd | hcd
  · have qb' : (3 : ℚ) ≤ b := by exact_mod_cast hbc.1
    have qc' : (3 : ℚ) ≤ c := by exact_mod_cast hbc.2
    linarith only [mul_le_mul_of_nonneg_left qb' (show 0 ≤ q by linarith),
      mul_le_mul_of_nonneg_left qc' (show 0 ≤ r by linarith),nd,hp,hq,hr,hsum]
  · have qb' : (3 : ℚ) ≤ b := by exact_mod_cast hbd.1
    have qd' : (3 : ℚ) ≤ d := by exact_mod_cast hbd.2
    linarith only [mul_le_mul_of_nonneg_left qb' (show 0 ≤ q by linarith),
      mul_le_mul_of_nonneg_left qd' (show 0 ≤ s by linarith),nc,hp,hq,hs,hsum]
  · have qc' : (3 : ℚ) ≤ c := by exact_mod_cast hcd.1
    have qd' : (3 : ℚ) ≤ d := by exact_mod_cast hcd.2
    linarith only [mul_le_mul_of_nonneg_left qc' (show 0 ≤ r by linarith),
      mul_le_mul_of_nonneg_left qd' (show 0 ≤ s by linarith),nb,hp,hr,hs,hsum]

lemma weight_bound (a b c d : ℕ) (h : kraft a b c d)
    (p q r s : ℚ) (hp : 19/100 ≤ p ∧ p ≤ 34/100) (hq : 19/100 ≤ q ∧ q ≤ 34/100)
    (hr : 19/100 ≤ r ∧ r ≤ 34/100) (hs : 19/100 ≤ s ∧ s ≤ 34/100)
    (hsum : p+q+r+s=1) : 2 ≤ p*a+q*b+r*c+s*d := by
  rcases h with ⟨ha,hb,hc,hd,h⟩
  by_cases ha' : a=1
  · subst a
    simpa using weight_bound_first b c d ⟨by omega,hb,hc,hd,h⟩
      p q r s hp.2 hq.1 hr.1 hs.1 hsum
  by_cases hb' : b=1
  · subst b
    have haveK : kraft 1 a c d := ⟨by omega,ha,hc,hd,by linarith only [h]⟩
    have qsum : q+p+r+s=1 := by linarith only [hsum]
    have ht := weight_bound_first a c d haveK q p r s hq.2 hp.1 hr.1 hs.1 qsum
    simpa only [Nat.cast_one,mul_one,add_comm (p*↑a) q] using ht
  by_cases hc' : c=1
  · subst c
    have haveK : kraft 1 a b d := ⟨by omega,ha,hb,hd,by linarith only [h]⟩
    have rsum : r+p+q+s=1 := by linarith only [hsum]
    have ht := weight_bound_first a b d haveK r p q s hr.2 hp.1 hq.1 hs.1 rsum
    push_cast
    linarith only [ht]
  by_cases hd' : d=1
  · subst d
    have haveK : kraft 1 a b c := ⟨by omega,ha,hb,hc,by linarith only [h]⟩
    have ssum : s+p+q+r=1 := by linarith only [hsum]
    have ht := weight_bound_first a b c haveK s p q r hs.2 hp.1 hq.1 hr.1 ssum
    push_cast
    linarith only [ht]
  have la : (2 : ℚ) ≤ a := by exact_mod_cast (show 2 ≤ a by omega)
  have lb : (2 : ℚ) ≤ b := by exact_mod_cast (show 2 ≤ b by omega)
  have lc : (2 : ℚ) ≤ c := by exact_mod_cast (show 2 ≤ c by omega)
  have ld : (2 : ℚ) ≤ d := by exact_mod_cast (show 2 ≤ d by omega)
  linarith only [mul_le_mul_of_nonneg_left la (show 0 ≤ p by linarith),
    mul_le_mul_of_nonneg_left lb (show 0 ≤ q by linarith),
    mul_le_mul_of_nonneg_left lc (show 0 ≤ r by linarith),
    mul_le_mul_of_nonneg_left ld (show 0 ≤ s by linarith),hsum]

def mean (p q r s : ℚ) (a b c d : ℕ) := p*a+q*b+r*c+s*d

theorem four_symbol_nonuniform_maximizer :
    kraft 2 2 2 2 ∧ mean (34/100) (26/100) (21/100) (19/100) 2 2 2 2 = 2 ∧
    (34/100 : ℚ) ≠ 1/4 ∧
    (∀ a b c d, kraft a b c d → 2 ≤ mean (34/100) (26/100) (21/100) (19/100) a b c d) ∧
    (∀ p q r s : ℚ, p+q+r+s=1 → mean p q r s 2 2 2 2 = 2) := by
  refine ⟨by norm_num [kraft],by norm_num [mean],by norm_num,?_,?_⟩
  · intro a b c d h
    exact weight_bound a b c d h _ _ _ _
      (by norm_num) (by norm_num) (by norm_num) (by norm_num) (by norm_num)
  · intro p q r s h
    unfold mean
    push_cast
    linarith

theorem uniform_four_symbol_code_is_optimal :
    kraft 2 2 2 2 ∧ mean (1/4) (1/4) (1/4) (1/4) 2 2 2 2 = 2 ∧
    (∀ a b c d, kraft a b c d → 2 ≤ mean (1/4) (1/4) (1/4) (1/4) a b c d) := by
  refine ⟨by norm_num [kraft],by norm_num [mean],?_⟩
  intro a b c d h
  exact weight_bound a b c d h _ _ _ _
    (by norm_num) (by norm_num) (by norm_num) (by norm_num) (by norm_num)

end BinaryCodeLengthsFour

#print axioms BinaryCodeLengthsFour.one_short
#print axioms BinaryCodeLengthsFour.weight_bound_first
#print axioms BinaryCodeLengthsFour.weight_bound
#print axioms BinaryCodeLengthsFour.four_symbol_nonuniform_maximizer
#print axioms BinaryCodeLengthsFour.uniform_four_symbol_code_is_optimal

namespace BinaryCodeLengths

set_option maxHeartbeats 1500000

noncomputable section

def kraft3 (a b c : ℕ) : Prop :=
  0 < a ∧ 0 < b ∧ 0 < c ∧ (1/2 : ℚ)^a + (1/2)^b + (1/2)^c ≤ 1
def kraft4 (a b c d : ℕ) : Prop :=
  0 < a ∧ 0 < b ∧ 0 < c ∧ 0 < d ∧
    (1/2 : ℚ)^a + (1/2)^b + (1/2)^c + (1/2)^d ≤ 1
def opt3 (p q r value : ℚ) : Prop :=
  (∃ a b c : ℕ, kraft3 a b c ∧ p*a+q*b+r*c = value) ∧
  ∀ a b c : ℕ, kraft3 a b c → value ≤ p*a+q*b+r*c
def opt4 (p q r s value : ℚ) : Prop :=
  (∃ a b c d : ℕ, kraft4 a b c d ∧ p*a+q*b+r*c+s*d = value) ∧
  ∀ a b c d : ℕ, kraft4 a b c d → value ≤ p*a+q*b+r*c+s*d

lemma three_lengths {a b c : ℕ} (h : kraft3 a b c) :
    (2 ≤ a ∧ 2 ≤ b ∧ 2 ≤ c) ∨ (a=1 ∧ 2≤b ∧ 2≤c) ∨
      (2≤a ∧ b=1 ∧ 2≤c) ∨ (2≤a ∧ 2≤b ∧ c=1) := by
  rcases h with ⟨ha,hb,hc,h⟩
  by_cases ha' : a=1 <;> by_cases hb' : b=1 <;> by_cases hc' : c=1
  all_goals first | omega | exfalso
  all_goals simp_all only [pow_one]
  all_goals have hpa : 0 < (1/2 : ℚ)^a := by positivity
  all_goals have hpb : 0 < (1/2 : ℚ)^b := by positivity
  all_goals have hpc : 0 < (1/2 : ℚ)^c := by positivity
  all_goals linarith

lemma exact_three_symbol_optima :
    opt3 (1/3) (1/3) (1/3) (5/3) ∧ opt3 (3/4) (1/8) (1/8) (5/4) := by
  have h12 : kraft3 1 2 2 := by norm_num [kraft3]
  constructor
  · refine ⟨⟨1,2,2,h12,by norm_num⟩,?_⟩
    intro a b c h
    rcases three_lengths h with hc | hc | hc | hc
    all_goals rcases hc with ⟨ha,hb,hc⟩
    all_goals have ca : (1 : ℚ) ≤ (a : ℚ) := by exact_mod_cast h.1
    all_goals have cb : (1 : ℚ) ≤ (b : ℚ) := by exact_mod_cast h.2.1
    all_goals have cc : (1 : ℚ) ≤ (c : ℚ) := by exact_mod_cast h.2.2.1
    all_goals try have ha' : (2 : ℚ) ≤ (a : ℚ) := by exact_mod_cast ha
    all_goals try have hb' : (2 : ℚ) ≤ (b : ℚ) := by exact_mod_cast hb
    all_goals try have hc' : (2 : ℚ) ≤ (c : ℚ) := by exact_mod_cast hc
    all_goals linarith
  · refine ⟨⟨1,2,2,h12,by norm_num⟩,?_⟩
    intro a b c h
    rcases three_lengths h with hc | hc | hc | hc
    all_goals rcases hc with ⟨ha,hb,hc⟩
    all_goals have ha' : (1 : ℚ) ≤ (a : ℚ) := by exact_mod_cast h.1
    all_goals have hb' : (1 : ℚ) ≤ (b : ℚ) := by exact_mod_cast h.2.1
    all_goals have hc' : (1 : ℚ) ≤ (c : ℚ) := by exact_mod_cast h.2.2.1
    all_goals first
      | have t : (2 : ℚ) ≤ (a : ℚ) := by exact_mod_cast ha
        linarith
      | have t : (2 : ℚ) ≤ (b : ℚ) := by exact_mod_cast hb
        have u : (2 : ℚ) ≤ (c : ℚ) := by exact_mod_cast hc
        linarith

theorem hot_endpoints_have_different_optimal_lengths :
    opt3 (1/3) (1/3) (1/3) (5/3) ∧ opt3 (3/4) (1/8) (1/8) (5/4) ∧
      (5/4 : ℚ) < 5/3 :=
  ⟨exact_three_symbol_optima.1,exact_three_symbol_optima.2,by norm_num⟩

theorem residual_suffix_formula_misses_the_first_digit :
    opt3 (3/4) (1/8) (1/8) (5/4) ∧
    (3/4 : ℚ)*1 + (1/8)*1 + (1/8)*1 = 1 ∧ (1 : ℚ) < 5/4 :=
  ⟨exact_three_symbol_optima.2,by norm_num,by norm_num⟩

def blockExponent (n : ℕ) : ℝ := -(∑ _i ∈ Finset.range n, (2 : ℝ))/2

theorem matched_code_exponential_moment_is_not_one :
    ∀ n : ℕ, 0 < n →
      Real.exp (-blockExponent n) = Real.exp n ∧
      Real.exp (-((n : ℝ)*(blockExponent n/n))) = Real.exp n ∧
      1 < Real.exp n := by
  intro n hn
  have hn' : (0 : ℝ) < n := by exact_mod_cast hn
  have hv : blockExponent n = -(n : ℝ) := by simp [blockExponent]; ring
  refine ⟨by simp [hv],?_,Real.one_lt_exp_iff.mpr hn'⟩
  rw [hv]
  congr 1
  field_simp

def fourCode (i : Fin 4) : List Bool :=
  if i.val=0 then [false,false] else if i.val=1 then [false,true]
  else if i.val=2 then [true,false] else [true,true]

theorem matched_prefix_code_has_failed_normalization {Ω : Type*} [Fintype Ω]
    (probability : Ω → ℝ) (weight_sum : ∑ o, probability o = 1) (n : ℕ) (hn : 0 < n) :
    (∀ i : Fin 4, (fourCode i).length = 2) ∧
    (∀ i j : Fin 4, i ≠ j → (fourCode i).isPrefixOf (fourCode j) = false) ∧
    (∀ a b c d, BinaryCodeLengthsFour.kraft a b c d →
      2 ≤ BinaryCodeLengthsFour.mean (1/4) (1/4) (1/4) (1/4) a b c d) ∧
    (∑ o, probability o * Real.exp (-blockExponent n)) = Real.exp n ∧
    (∑ o, probability o * Real.exp (-((n : ℝ)*(blockExponent n/n)))) = Real.exp n ∧
    1 < Real.exp n := by
  obtain ⟨h₁,h₂,h₃⟩ := matched_code_exponential_moment_is_not_one n hn
  refine ⟨?_,?_,BinaryCodeLengthsFour.uniform_four_symbol_code_is_optimal.2.2,
    by rw [← Finset.sum_mul,weight_sum,one_mul,h₁],
    by rw [← Finset.sum_mul,weight_sum,one_mul,h₂],h₃⟩
  · intro i
    fin_cases i <;> decide +kernel
  · intro i j
    fin_cases i <;> fin_cases j <;> decide +kernel


end

end BinaryCodeLengths

#print axioms BinaryCodeLengths.three_lengths
#print axioms BinaryCodeLengths.exact_three_symbol_optima
#print axioms BinaryCodeLengths.hot_endpoints_have_different_optimal_lengths
#print axioms BinaryCodeLengths.residual_suffix_formula_misses_the_first_digit
#print axioms BinaryCodeLengths.matched_code_exponential_moment_is_not_one



#print axioms BinaryCodeLengths.matched_prefix_code_has_failed_normalization
