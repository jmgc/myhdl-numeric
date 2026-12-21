from myhdl import block, always, enum, Signal, uintba

ACTIVE_LOW = bool(0)
FRAME_SIZE = 8
t_state = enum('SEARCH', 'CONFIRM', 'SYNC', encoding="one_hot")


@block
def framer_ctrl(SOF, state, sync_flag, clk, reset_n):

    """ Framing control FSM.

    SOF -- start-of-frame output bit
    state -- framer state output
    sync_flag -- sync pattern found indication input
    clk -- clock input
    reset_n -- active low reset

    """

    index = Signal(uintba(0, 8))  # position in frame

    @always(clk.posedge, reset_n.negedge)
    def FSM():
        if reset_n == ACTIVE_LOW:
            SOF.next = 0
            index.next = 0
            state.next = t_state.SEARCH
        else:
            index.next = (index + 1) % FRAME_SIZE
            SOF.next = 0
            if state == t_state.SEARCH:
                index.next = 1
                if sync_flag:
                    state.next = t_state.CONFIRM
            elif state == t_state.CONFIRM:
                if index == 0:
                    if sync_flag:
                        state.next = t_state.SYNC
                    else:
                        state.next = t_state.SEARCH
            elif state == t_state.SYNC:
                if index == 0:
                    if not sync_flag:
                        state.next = t_state.SEARCH
                SOF.next = (index == FRAME_SIZE-1)
            else:
                raise ValueError("Undefined state")

    return FSM


def main():

    SOF = Signal(bool(0))
    sync_flag = Signal(bool(0))
    clk = Signal(bool(0))
    reset_n = Signal(bool(1))
    state = Signal(t_state.SEARCH)

    framer_ctrl_inst = framer_ctrl(SOF, state, sync_flag, clk, reset_n)

    framer_ctrl_inst.convert(hdl='Verilog')
    framer_ctrl_inst.convert(hdl='VHDL')


if __name__ == '__main__':
    main()
