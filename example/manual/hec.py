from myhdl import uintba, concat

COSET = uintba(0x55, 8)


def calculateHec(header):
    """ Return hec for an ATM header, represented as a 32-bit uintba.

    The hec polynomial is 1 + x + x**2 + x**8.
    """
    hec = uintba(0, 8)
    for bit in header[32:]:
        hec[8:] = concat(hec[7:2],
                         bit ^ hec[1] ^ hec[7],
                         bit ^ hec[0] ^ hec[7],
                         bit ^ hec[7]
                        )
    return hec ^ COSET


headers = (0x00000000,
           0x01234567,
           0xbac6f4ca
          )


def main():
    for header in headers:
        print(hex(calculateHec(uintba(header, 32))))


if __name__ == '__main__':
    main()
