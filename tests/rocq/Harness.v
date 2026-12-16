(* Operational environment for the generated Small Arm prompt monad. *)
From SailStdpp Require Export Base.
From SailSmallArm Require Import armV8_types armV8.
Import ListNotations.
Open Scope Z_scope.

Definition code_base : Z := 0x40000100.
Definition data_base : Z := 0x50000000.
Definition gp := [R0;R1;R2;R3;R4;R5;R6;R7;R8;R9;R10;R11;R12;R13;R14;R15;
                  R16;R17;R18;R19;R20;R21;R22;R23;R24;R25;R26;R27;R28;R29;R30;SP_EL0].

Record cpu := CPU { regs : regstate; ram : list Z }.
Definition pc (c : cpu) := UInt (register_lookup _PC c.(regs)).

Definition initial (xs : list Z) :=
  let r := fold_left (fun rs '(k, v) => register_set (R_bitvector_64 k) (to_bits 64 v) rs)
                     (combine gp xs) init_regstate in
  let r := register_set NZCV (to_bits 32 (Z.shiftl (nth 32 xs 0) 28)) r in
  CPU (register_set _PC (to_bits 64 code_base) r) (skipn 33 xs).

Definition snapshot (reason : Z) (c : cpu) : list Z :=
  reason :: pc c ::
  (map (fun r => UInt (register_lookup (R_bitvector_64 r) c.(regs))) gp ++
   (Z.shiftr (UInt (register_lookup NZCV c.(regs))) 28 :: c.(ram)))%list.

Definition fetch_bytes (words : list Z) : list Z :=
  flat_map (fun w => map (fun i => Z.land (Z.shiftr w i) 255) [0;8;16;24]) words.

Definition inside (base a : Z) (len size : nat) :=
  (base <=? a) && (a + Z.of_nat size <=? base + Z.of_nat len).

Definition read_bytes (words : list Z) (c : cpu) (a : Z) (size : nat) :=
  if inside data_base a (length c.(ram)) size then
    Some (firstn size (skipn (Z.to_nat (a - data_base)) c.(ram)))
  else if inside code_base a (4 * length words)%nat size then
    Some (firstn size (skipn (Z.to_nat (a - code_base)) (fetch_bytes words)))
  else None.

(* Terminal reasons. 0 normal, 1 undefined, 2 data fault, 3 breakpoint,
   4 alignment, 5 instruction address, 6 model exit, 7 assertion/error,
   8 unsupported effect, 9 fuel exhausted. An exit is never a fault match. *)
Definition instruction (word : Z) : M unit :=
  bind (decode (to_bits 32 word)) (fun d =>
    match d with
    | Some (Unallocated _) => Fail "unallocated"
    | Some i => execute i
    | None => Fail "no decode"
    end).

(* The Sail byte-vector conversion uses most significant byte first.
   Our memory is addressed from the least significant byte on this host. *)
Fixpoint effects (words : list Z) (c : cpu) (branched : bool) (m : M unit)
  : list (Z * cpu) :=
  let r := c.(regs) in
  match m with
  | Done _ =>
      let r := if branched then r else register_set _PC (to_bits 64 (pc c + 4)) r in
      [(0, CPU r c.(ram))]
  | Read_reg k f => effects words c branched (f (register_lookup k r))
  | Write_reg k v next =>
      effects words (CPU (register_set k v r) c.(ram))
              (branched || register_beq k _PC) next
  | Read_mem _ addr n f =>
      match read_bytes words c (Z.of_N addr) n with
      | Some bs => effects words c branched (f (map (to_bits 8) (rev bs)))
      | None => [(2, c)]
      end
  | Write_mem _ addr n bs f =>
      let a := Z.of_N addr in
      if inside data_base a (length c.(ram)) n then
        let i := Z.to_nat (a - data_base) in
        let bytes := (firstn i c.(ram) ++ map (@UInt 8) (rev bs) ++
                      skipn (i+n) c.(ram))%list in
        effects words (CPU r bytes) branched (f true)
      else [(2,c)]
  (* Translation creates an unused undefined write bit in NoFault. *)
  | Choose "undefined_bool" ChooseBool f => effects words c branched (f false)
  | Excl_res f => (effects words c branched (f false) ++
                   effects words c branched (f true))%list
  | Write_ea _ _ _ next | Prompt_monad.Barrier _ next
  | Footprint next | Print _ next => effects words c branched next
  | Fail msg =>
      [(if String.eqb msg "unallocated" then 1 else
        if String.eqb msg "exit" then 6 else 7, c)]
  | _ => [(8,c)]
  end.

Fixpoint run (fuel : nat) (words : list Z) (stop : nat) (c : cpu) : list (list Z) :=
  let offset := pc c - code_base in
  let index := Z.to_nat (offset / 4) in
  if (offset <? 0) || negb (offset mod 4 =? 0) || Nat.ltb (length words) index
  then [snapshot 5 c]
  else if Nat.leb stop index then [snapshot 0 c]
  else match fuel with
  | O => [snapshot 9 c]
  | S n =>
      flat_map (fun '(reason, next) =>
        if reason =? 0 then run n words stop next else [snapshot reason next])
        (effects words c false (instruction (nth index words 0)))
  end.

Fixpoint same (xs ys : list Z) : bool :=
  match xs,ys with
  | [],[] => true
  | x::xs',y::ys' => (x =? y) && same xs' ys'
  | _,_ => false
  end.

Definition outcomes (words input : list Z) (stop : nat) :=
  run (length words) words stop (initial input).

Definition agrees (words input : list Z) (stop : nat) (observed : list Z) :=
  existsb (same observed) (outcomes words input stop).

Definition compare_case (words input : list Z) (stop : nat) (observed : list Z) :=
  let states := outcomes words input stop in
  if existsb (same observed) states then [] else states.

(* Sparse transmission of input and observation values. Each replacement
   is an absolute index in the agreed 65-element state vector. *)
Fixpoint amend (xs : list Z) (changes : list (nat * Z)) : list Z :=
  match changes with
  | [] => xs
  | (i,v)::rest => amend (firstn i xs ++ v :: skipn (S i) xs)%list rest
  end.
