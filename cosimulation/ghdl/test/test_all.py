import sys

sys.path.append("../../test")

import test_bin2gray, test_inc, test_dff, test_fixadd, test_wide

# modules = (test_dff,  )
modules = (test_bin2gray, test_inc, test_dff, test_fixadd, test_wide)

import unittest

tl = unittest.defaultTestLoader
def suite():
    alltests = unittest.TestSuite()
    for m in modules:
        alltests.addTest(tl.loadTestsFromModule(m))
    return alltests

def main():
    unittest.main(defaultTest='suite',
                  testRunner=unittest.TextTestRunner(verbosity=2))
    

if __name__ == '__main__':
    main()
