/* Runs at 0x54000 from RAM. Reconstructs the identified vendor loader's CRT
 * state and selects its ordinary update task without changing loader flash. */
.text
.global loader_transition
loader_transition:
    psrclr ie
    movih r0, 0x1100
    movi r1, 0
    st.w r1, (r0, 0x408)
    st.w r1, (r0, 0x560)
    movih r2, 0x140f
    st.w r1, (r2, 0x0c)
    ld.w r3, (r2, 0)
    bseti r3, 1
    st.w r3, (r2, 0)
    st.w r1, (r0, 0x5c)
    movi r3, 4
    st.w r3, (r0, 0x30)
    lrw r1, 0x80000100
    mtcr r1, cr<0,0>
    lrw r14, 0x50000
    lrw r7, 0x10000
    mtcr r7, cr<1,0>
    lrw r8, 0xe000f000
    movi r7, 1
    st.w r7, (r8,4)
    movi r7, 4
    st.w r7, (r8,0)
    lrw r7, 0x300002d
    st.w r7, (r8,8)
    ld.w r7, (r8,0)
    bseti r7, 0
    st.w r7, (r8,0)
    lrw r0, 0x18000800
    lrw r1, 0x03001d00
    movi r2, 0x44
    bsr copy_words
    lrw r0, 0x10000
    lrw r1, 0x03001f48
    lrw r2, 0x2a60
    bsr copy_words
    lrw r0, 0x12a60
    lrw r2, 0x17090
    movi r1, 0
1:  st.w r1,(r0,0)
    addi r0,4
    cmphs r0,r2
    bf 1b
    lrw r0, 0x17100
    lrw r1, task_bytes
    lrw r2, task_bytes_end-task_bytes
    bsr copy_words
    lrw r0,0x125a4
    lrw r1,0x17100
    st.w r1,(r0,0)
    lrw r3,0x1252c
    jmp r3
copy_words:
    ld.w r3,(r1,0)
    st.w r3,(r0,0)
    addi r0,4
    addi r1,4
    subi r2,4
    bnez r2,copy_words
    rts
.align 2
task_bytes:
.incbin "loader-task.bin"
task_bytes_end:
