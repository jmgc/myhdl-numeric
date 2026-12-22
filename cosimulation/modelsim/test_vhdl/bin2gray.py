from _questa import questa_cosim

def bin2gray(B, G, width):
    return questa_cosim('bin2gray', dict(b=B), dict(g=G),
                        generics={'width': width},
                        widths={'b': width, 'g': width})
