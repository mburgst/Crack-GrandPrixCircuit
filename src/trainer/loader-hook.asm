.encoding "petscii_upper"
// Resident extension of the universal patcher, installed only with trainers on.
// The adapter calls HookE instead of MyLoad. After GP has been loaded (and
// patched to NTSC where needed) it also loads the race trainer and installs it.
// The adapter only looks at A, so the changed carry does not matter.
// Input symbols: MyLoad FileName KrillLoadRaw TrainerName NearRtsC HookF Install
#import "hook-symbols.asm"
* = $4000
.pseudopc HookE {
    jsr MyLoad
    bcs NearRtsC
    ldx FileName+1
    jmp HookF
HookEEnd:
.errorif HookEEnd > $fff0, "loader hook E too large: the title writes $fff0-$fff9"
}
HookFBlob:
.pseudopc HookF {
    cpx #$50                // "P"
    bne !+
    ldx FileName
    cpx #$47                // "G"
    bne !+
    ldx #<TrainerName
    ldy #>TrainerName
    clc
    jsr KrillLoadRaw
    bcs !+
    jmp Install
!:  rts
HookFEnd:
.errorif HookFEnd > $01bc, "loader hook F too large: the stack reaches $01c4"
}
