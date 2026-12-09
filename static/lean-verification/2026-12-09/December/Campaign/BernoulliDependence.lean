import Mathlib.Data.Rat.Lemmas
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Linarith
import Mathlib.Tactic.Ring

namespace BernoulliDependence

structure Cells where
  p000 : ℚ
  p001 : ℚ
  p010 : ℚ
  p011 : ℚ
  p100 : ℚ
  p101 : ℚ
  p110 : ℚ
  p111 : ℚ

def total (p : Cells) :=
  p.p000 + p.p001 + p.p010 + p.p011 + p.p100 + p.p101 + p.p110 + p.p111

def Law (p : Cells) : Prop :=
  0 ≤ p.p000 ∧ 0 ≤ p.p001 ∧ 0 ≤ p.p010 ∧ 0 ≤ p.p011 ∧
  0 ≤ p.p100 ∧ 0 ≤ p.p101 ∧ 0 ≤ p.p110 ∧ 0 ≤ p.p111 ∧ total p = 1

def a (p : Cells) := p.p000 + p.p001 + p.p010 + p.p011
def b (p : Cells) := p.p000 + p.p001 + p.p100 + p.p101
def c (p : Cells) := p.p000 + p.p010 + p.p100 + p.p110
def ab (p : Cells) := p.p000 + p.p001
def ac (p : Cells) := p.p000 + p.p010
def bc (p : Cells) := p.p000 + p.p100

def witness : Cells := ⟨4/32, 5/32, 5/32, 2/32, 5/32, 2/32, 2/32, 7/32⟩

theorem top_deviation_zero_without_pairwise_independence :
    Law witness ∧ 0 < a witness ∧ a witness < 1 ∧
    0 < b witness ∧ b witness < 1 ∧ 0 < c witness ∧ c witness < 1 ∧
    witness.p000 - a witness * b witness * c witness = 0 ∧
    ab witness ≠ a witness * b witness := by
  norm_num [Law, total, witness, a, b, c, ab]

def productLaw (q : ℚ) : Cells :=
  ⟨q^3, q^2*(1-q), q^2*(1-q), q*(1-q)^2, q^2*(1-q), q*(1-q)^2,
    q*(1-q)^2, (1-q)^3⟩

def theta : ℚ := 161/200

theorem printed_third_branch_excludes_product_law :
    let p := productLaw theta
    Law p ∧ a p = theta ∧ b p = theta ∧ c p = theta ∧
    ab p = theta^2 ∧ ac p = theta^2 ∧ bc p = theta^2 ∧
    4/5 < theta ∧ 0 < 4*theta-1 ∧ (4*theta-1)^2 < 5 ∧
    1 + theta - 2*theta^2 < p.p000 := by
  norm_num [Law, total, productLaw, theta, a, b, c, ab, ac, bc]

def withTriple (q t : ℚ) : Cells :=
  ⟨t, q^2-t, q^2-t, q-2*q^2+t, q^2-t, q-2*q^2+t, q-2*q^2+t,
    1-3*q+3*q^2-t⟩

theorem exact_compatibility_interval (q t : ℚ) :
    (∃ p : Cells, Law p ∧ a p = q ∧ b p = q ∧ c p = q ∧
       ab p = q^2 ∧ ac p = q^2 ∧ bc p = q^2 ∧ p.p000 = t) ↔
    max 0 (2*q^2-q) ≤ t ∧ t ≤ min (q^2) (1-3*q+3*q^2) := by
  constructor
  · rintro ⟨p, ⟨h0,h1,h2,h3,h4,h5,h6,h7,ht⟩, ha,hb,hc,hab,hac,hbc,he⟩
    simp only [a,b,c,ab,ac,bc] at ha hb hc hab hac hbc
    unfold total at ht
    rw [max_le_iff, le_min_iff]
    exact ⟨⟨by linarith, by linarith⟩, ⟨by linarith, by linarith⟩⟩
  · intro h
    rw [max_le_iff, le_min_iff] at h
    obtain ⟨⟨h0,h1⟩,h2,h3⟩ := h
    refine ⟨withTriple q t, ?_, ?_, ?_, ?_, ?_, ?_, ?_, rfl⟩
    · unfold Law total withTriple
      dsimp
      exact ⟨h0, by linarith, by linarith, by linarith, by linarith,
        by linarith, by linarith, by linarith, by ring⟩
    all_goals simp only [a,b,c,ab,ac,bc,withTriple]; ring

def productZero (p : Cells) := a p * b p * c p

def upperDenominator (p : Cells) := min (a p) (min (b p) (c p)) - productZero p
def lowerDenominator (p : Cells) := productZero p - max (a p+b p+c p-2) 0

def coefficient (p : Cells) :=
  if productZero p ≤ p.p000 then (p.p000-productZero p)/upperDenominator p
  else (p.p000-productZero p)/lowerDenominator p

theorem normalized_top_coefficient :
    0 < upperDenominator witness ∧ 0 < lowerDenominator witness ∧
    coefficient witness = 0 ∧ ab witness ≠ a witness*b witness := by
  norm_num [coefficient,productZero,upperDenominator,lowerDenominator,witness,a,b,c,ab,
    min_def,max_def]

#print axioms BernoulliDependence.normalized_top_coefficient
#print axioms BernoulliDependence.top_deviation_zero_without_pairwise_independence
#print axioms BernoulliDependence.printed_third_branch_excludes_product_law
#print axioms BernoulliDependence.exact_compatibility_interval
end BernoulliDependence




