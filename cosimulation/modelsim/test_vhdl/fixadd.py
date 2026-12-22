from _questa import questa_cosim

def fixadd(a, b, y, sa, sy):
    return questa_cosim('fixadd', dict(a=a, b=b, sa=sa), dict(y=y, sy=sy))
