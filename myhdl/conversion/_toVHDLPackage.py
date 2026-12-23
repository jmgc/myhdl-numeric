#  This file is part of the myhdl library, a Python package for using
#  Python as a Hardware Description Language.
#
#  Copyright (C) 2003-2008 Jan Decaluwe
#
#  The myhdl library is free software; you can redistribute it and/or
#  modify it under the terms of the GNU Lesser General Public License as
#  published by the Free Software Foundation; either version 2.1 of the
#  License, or (at your option) any later version.
#
#  This library is distributed in the hope that it will be useful, but
#  WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
#  Lesser General Public License for more details.
#
#  You should have received a copy of the GNU Lesser General Public
#  License along with this library; if not, write to the Free Software
#  Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA 02111-1307 USA

from __future__ import absolute_import
from .. import __version__

_version = __version__.replace('.', '')
_shortversion = _version.replace('dev', '')


def _package(version=None, fixed=False):
    result = """\
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use IEEE.math_real.ceil;
use IEEE.math_real.floor;
use IEEE.math_real.log2;
"""
    if version == "93":
        result += """
use ieee.standard_additions.all;
use ieee.numeric_std_additions.all;
"""
    if fixed:
        result += """
use ieee.fixed_float_types.all;
use ieee.fixed_pkg.all;
"""
    if version != "93":
        # VHDL-2008
        result += """
use std.env.all;
"""
    result += """
package pck_myhdl_%(version)s is

    function stdl (arg: boolean) return std_logic;

    function stdl (arg: integer) return std_logic;

    function stdl (arg: std_logic_vector) return std_logic;

    function stdl (arg: unsigned) return std_logic;

    function stdl (arg: signed) return std_logic;

    function to_unsigned (arg: boolean; size: natural) return unsigned;

    function to_signed (arg: boolean; size: natural) return signed;

    function to_integer(arg: boolean) return integer;

    function to_integer(arg: std_logic) return integer;

    function to_unsigned (arg: std_logic; size: natural) return unsigned;

    function to_signed (arg: std_logic; size: natural) return signed;

    function bool (arg: std_logic) return boolean;

    function bool (arg: unsigned) return boolean;

    function bool (arg: signed) return boolean;

    function bool (arg: integer) return boolean;

    function bool (arg: std_logic_vector) return boolean;

    function "abs" (arg: unsigned) return unsigned;

    function "-" (arg: unsigned) return signed;

    function tern_op(cond: boolean; if_true: std_logic; if_false: std_logic) return std_logic;

    function tern_op(cond: boolean; if_true: std_logic_vector; if_false: std_logic_vector) return std_logic_vector;

    function tern_op(cond: boolean; if_true: unsigned; if_false: unsigned) return unsigned;

    function tern_op(cond: boolean; if_true: signed; if_false: signed) return signed;
    
    function ceil_log2(arg: integer) return natural;
    
    function swap(arg: std_logic_vector) return std_logic_vector;
    
    function swap(arg: unresolved_unsigned) return unresolved_unsigned;
    
    function swap(arg: unresolved_signed) return unresolved_signed;
    
    procedure finish_simulation;
"""
    result += """
    function c_l2u (arg: std_logic; size: natural) return unsigned;

    function c_l2s (arg: std_logic; size: natural) return signed;

    function c_n2u (arg: natural) return unsigned;
    
    function c_n2u (arg: natural; size: natural) return unsigned;
    
    function c_i2s (arg: integer) return signed;
    
    function c_i2u (arg: integer; size: natural) return unsigned;

    function c_i2s (arg: integer; size: natural) return signed;

    function c_u2u (arg: unsigned; size: natural) return unsigned;

    function c_u2s (arg: unsigned; size: natural) return signed;

    function c_s2u (arg: signed; size: natural) return unsigned;

    function c_s2s (arg: signed; size: natural) return signed;

    function t_resize (arg: signed; size: natural) return signed;

    function t_resize (arg: signed; size_res: signed) return signed;

    function t_resize (arg: unsigned; size: natural) return unsigned;

    function t_resize (arg: unsigned; size_res: unsigned) return unsigned;

    -- Python's floor division: the quotient rounds toward minus infinity
    -- (VHDL's "/" truncates; its "mod" already floors)
    function t_floordiv (a, b: integer) return integer;

    function t_floordiv (a, b: signed) return signed;

    function t_floordiv (a: signed; b: integer) return signed;

    function t_floordiv (a: integer; b: signed) return signed;

    -- the decimal digits of a signed vector of any width
    function t_dstring (arg: signed) return string;
"""
    if fixed:
        result += """
    -- the decimal value of an sfixed, as Python's format(x, 'f') of an
    -- sfixba: exact with all the fraction places (precision < 0), or
    -- rounded half to even to precision places; right aligned in width
    function t_fstring (arg: sfixed; precision: integer; width: natural)
        return string;

    function bool (arg: sfixed) return boolean;

    function floor (arg: sfixed) return sfixed;

    -- the floor of the exact quotient of two sfixed (the quotient is not
    -- rounded first); an integer or a real in the other's format
    function t_floordiv (a, b: sfixed) return sfixed;

    function t_floordiv (a: sfixed; b: integer) return sfixed;

    function t_floordiv (a: integer; b: sfixed) return sfixed;

    function t_floordiv (a: sfixed; b: real) return sfixed;

    function t_floordiv (a: real; b: sfixed) return sfixed;

    function swap(arg: sfixed) return sfixed;

    function c_l2f (arg: std_logic; high: integer; low: integer) return sfixed;

    -- a real in an sfixed format, rounded as an sfixba rounds a float
    function c_r2f (arg: real; high: integer; low: integer;
                    overflow_style: fixed_overflow_style_type;
                    round_style: fixed_round_style_type) return sfixed;

    function c_i2f (arg: integer;
                    high: integer;
                    low: integer;
                    overflow_style : fixed_overflow_style_type := fixed_overflow_style;
                    round_style    : fixed_round_style_type    := fixed_round_style
                    ) return sfixed;

    function c_u2f (arg: unsigned;
                    high: integer;
                    low: integer;
                    overflow_style : fixed_overflow_style_type := fixed_overflow_style;
                    round_style    : fixed_round_style_type    := fixed_round_style
                    ) return sfixed;

    function c_s2f (arg: signed;
                    high: integer;
                    low: integer;
                    overflow_style : fixed_overflow_style_type := fixed_overflow_style;
                    round_style    : fixed_round_style_type    := fixed_round_style
                    ) return sfixed;

    function c_f2f (arg: sfixed;
                    high: integer;
                    low: integer;
                    overflow_style : fixed_overflow_style_type := fixed_overflow_style;
                    round_style    : fixed_round_style_type    := fixed_round_style
                    ) return sfixed;

    function c_f2u (arg: sfixed; size: natural) return unsigned;

    function c_f2s (arg: sfixed; size: natural) return signed;

    function t_i2f (arg: integer; high: integer; low: integer) return sfixed;
    
    function t_f2u (arg: sfixed; size: natural) return unsigned;

    function t_f2s (arg: sfixed; size: natural) return signed;

    function t_f2f (arg: sfixed; high: integer; low: integer) return sfixed;

    function t_u2f (arg: unsigned; high: integer; low: integer) return sfixed;

    function t_s2f (arg: signed; high: integer; low: integer) return sfixed;
    
    function c_u2r (arg: unsigned) return real;
    
    function c_s2r (arg: signed) return real;

    function c_str2f (value: std_logic_vector; high: integer; low: integer)
            return sfixed;

    function c_str2f (value: std_logic_vector) return sfixed;

    function tern_op (cond: boolean; if_true: sfixed; if_false: sfixed) return sfixed;

    function slice (arg: sfixed) return sfixed;

    function my_resize (
        arg                     : UNRESOLVED_sfixed;          -- input
        constant left_index     : INTEGER;  -- integer portion
        constant right_index    : INTEGER;  -- size of fraction
        constant overflow_style : fixed_overflow_style_type := fixed_overflow_style;
        constant round_style    : fixed_round_style_type    := fixed_round_style)
        return UNRESOLVED_sfixed;

    function my_resize (
        arg                     : UNRESOLVED_sfixed;  -- input
        size_res                : UNRESOLVED_sfixed;  -- for size only
        constant overflow_style : fixed_overflow_style_type := fixed_overflow_style;
        constant round_style    : fixed_round_style_type    := fixed_round_style)
        return UNRESOLVED_sfixed;

"""
    result += """
end pck_myhdl_%(version)s;


package body pck_myhdl_%(version)s is

    function stdl (arg: boolean) return std_logic is
    begin
        if arg then
            return '1';
        else
            return '0';
        end if;
    end function stdl;

    function stdl (arg: integer) return std_logic is
    begin
        if arg /= 0 then
            return '1';
        else
            return '0';
        end if;
    end function stdl;

    -- a one-bit vector as a bit, as a bool signal takes it
    function stdl (arg: std_logic_vector) return std_logic is
    begin
        return arg(arg'low);
    end function stdl;

    function stdl (arg: unsigned) return std_logic is
    begin
        return arg(arg'low);
    end function stdl;

    function stdl (arg: signed) return std_logic is
    begin
        return arg(arg'low);
    end function stdl;


    function to_unsigned (arg: boolean; size: natural) return unsigned is
        variable res: unsigned(size-1 downto 0);
    begin
        res := (others => '0');
        if arg then
            res(0):= '1';
        end if;
        return res;
    end function to_unsigned;

    function to_signed (arg: boolean; size: natural) return signed is
        variable res: signed(size-1 downto 0);
    begin
        res := (others => '0');
        if arg then
            res(0) := '1';
        end if;
        return res; 
    end function to_signed;

    function to_integer(arg: boolean) return integer is
    begin
        if arg then
            return 1;
        else
            return 0;
        end if;
    end function to_integer;

    function to_integer(arg: std_logic) return integer is
    begin
        if arg = '1' then
            return 1;
        else
            return 0;
        end if;
    end function to_integer;

    function to_unsigned (arg: std_logic; size: natural) return unsigned is
        variable res: unsigned(size-1 downto 0);
    begin
        res := (others => '0');
        res(0):= arg;
        return res;
    end function to_unsigned;

    function to_signed (arg: std_logic; size: natural) return signed is
        variable res: signed(size-1 downto 0);
    begin
        res := (others => '0');
        res(0) := arg;
        return res; 
    end function to_signed;

    function bool (arg: std_logic) return boolean is
    begin
        return arg = '1';
    end function bool;

    function bool (arg: unsigned) return boolean is
    begin
        return arg /= 0;
    end function bool;

    function bool (arg: signed) return boolean is
    begin
        return arg /= 0;
    end function bool;

    function bool (arg: integer) return boolean is
    begin
        return arg /= 0;
    end function bool;

    function bool (arg: std_logic_vector) return boolean is
    begin
        return unsigned(arg) /= 0;
    end function bool;

    -- abs of a uintba is the value, as in simulation
    function "abs" (arg: unsigned) return unsigned is
    begin
        return arg;
    end function "abs";

    function "-" (arg: unsigned) return signed is
    begin
        return - signed(resize(arg, arg'length+1));
    end function "-";

    function tern_op(cond: boolean; if_true: std_logic; if_false: std_logic) return std_logic is
    begin
        if cond then
            return if_true;
        else
            return if_false;
        end if;
    end function tern_op;

    function tern_op(cond: boolean; if_true: std_logic_vector; if_false: std_logic_vector) return std_logic_vector is
    begin
        if cond then
            return if_true;
        else
            return if_false;
        end if;
    end function tern_op;

    function tern_op(cond: boolean; if_true: unsigned; if_false: unsigned) return unsigned is
    begin
        if cond then
            return if_true;
        else
            return if_false;
        end if;
    end function tern_op;

    function tern_op(cond: boolean; if_true: signed; if_false: signed) return signed is
    begin
        if cond then
            return if_true;
        else
            return if_false;
        end if;
    end function tern_op;

    function ceil_log2 (arg: integer) return natural is
        variable value: natural;
        variable result: natural;
    begin
        result := 0;
        if arg < 0 then
            value := -arg;
            result := 1;
        else
            value := arg;
        end if;
        result := result + integer(ceil(log2(real(value))));
        return result;
    end function ceil_log2;
    
    function swap(arg: std_logic_vector) return std_logic_vector is
        variable result: std_logic_vector(arg'range);
    begin
        -- mirror within the range, whatever its low index
        for i in arg'range loop
            result(i) := arg(arg'high + arg'low - i);
        end loop;
        return result;
    end function swap;
    
    function swap(arg: unresolved_unsigned) return unresolved_unsigned is
    begin
        return unresolved_unsigned(swap(std_logic_vector(arg)));
    end function swap;
    
    function swap(arg: unresolved_signed) return unresolved_signed is
    begin
        return unresolved_signed(swap(std_logic_vector(arg)));
    end function swap;
"""
    result += """
    function c_l2u (arg: std_logic; size: natural) return unsigned is
        variable result: unsigned((size - 1) downto 0);
    begin
        result := (others => '0');
        result(0) := arg;
        return result;
    end function c_l2u;

    function c_l2s (arg: std_logic; size: natural) return signed is
        constant r_high: integer := maximum(size - 1, 0);
        variable result: signed(r_high downto 0);
    begin
        result := (others => '0');
        result(0) := arg;
        return result;
    end function c_l2s;

    function c_n2u (arg: natural) return unsigned is
        constant high: natural := ceil_log2(natural'high);
    begin
        return to_unsigned(arg, high);
    end function c_n2u;
    
    function c_n2u (arg: natural; size: natural) return unsigned is
        constant high: natural := ceil_log2(natural'high);
        constant i_high: natural := maximum(size, high) + 1;
        constant i_size: natural := size - 1;
    begin
        return unsigned(to_unsigned(arg, i_high)(i_size downto 0));
    end function c_n2u;
    
    function c_i2s (arg: integer) return signed is
        constant high: natural := ceil_log2(integer'high) + 1;
    begin
        return to_signed(arg, high);
    end function c_i2s;

    function c_i2u (arg: integer; size: natural) return unsigned is
        constant high: natural := ceil_log2(natural'high);
        constant i_high: natural := maximum(size, high) + 1;
        constant i_size: natural := size - 1;
    begin
        return unsigned(to_signed(arg, i_high)(i_size downto 0));
    end function c_i2u;

    function c_i2s (arg: integer; size: natural) return signed is
        constant high: natural := ceil_log2(natural'high) + 1;
        constant i_high: natural := maximum(size + 1, high) + 1;
        constant i_size: natural := size - 1;
    begin
        return to_signed(arg, i_high)(i_size downto 0);
    end function c_i2s;

    function c_u2u (arg: unsigned; size: natural) return unsigned is
    begin
        return resize(arg, size);
    end function c_u2u;

    function c_u2s (arg: unsigned; size: natural) return signed is
    begin
        return signed(resize(arg, size));
    end function c_u2s;

    function c_s2u (arg: signed; size: natural) return unsigned is
    begin
        -- the bits read as unsigned, then zero-extended or truncated, as
        -- a sintba becomes a uintba in simulation
        return resize(unsigned(arg), size);
    end function c_s2u;

    function c_s2s (arg: signed; size: natural) return signed is
        constant t_size: natural    := size + 1;
        constant o_left: natural    := size - 1;
        variable tmp: signed(size downto 0);
    begin
        tmp := resize(arg, t_size);
        return tmp(o_left downto 0);
    end function c_s2s;

    -- .resize() of a uintba or sintba: sign- or zero-extends when it
    -- widens, keeps the low bits (wraps) when it narrows, as in simulation
    -- (numeric_std resize keeps the sign bit of a signed value instead)
    function t_resize (arg: signed; size: natural) return signed is
    begin
        return c_s2s(arg, size);
    end function t_resize;

    function t_resize (arg: signed; size_res: signed) return signed is
    begin
        return c_s2s(arg, size_res'length);
    end function t_resize;

    function t_resize (arg: unsigned; size: natural) return unsigned is
    begin
        return resize(arg, size);
    end function t_resize;

    function t_resize (arg: unsigned; size_res: unsigned) return unsigned is
    begin
        return resize(arg, size_res'length);
    end function t_resize;

    function t_floordiv (a, b: integer) return integer is
        variable q: integer;
    begin
        q := a / b;
        if (a rem b /= 0) and ((a < 0) /= (b < 0)) then
            q := q - 1;
        end if;
        return q;
    end function t_floordiv;

    function t_floordiv (a, b: signed) return signed is
        variable q: signed(a'length-1 downto 0);
    begin
        q := a / b;
        if (a rem b /= 0) and ((a < 0) /= (b < 0)) then
            q := q - 1;
        end if;
        return q;
    end function t_floordiv;

    function t_floordiv (a: signed; b: integer) return signed is
        variable q: signed(a'length-1 downto 0);
    begin
        q := a / b;
        if (a rem b /= 0) and ((a < 0) /= (b < 0)) then
            q := q - 1;
        end if;
        return q;
    end function t_floordiv;

    function t_floordiv (a: integer; b: signed) return signed is
    begin
        return t_floordiv(to_signed(a, b'length), b);
    end function t_floordiv;

    function t_dstring (arg: signed) return string is
        -- one bit more, so that the most negative value can be negated
        variable v: signed(arg'length downto 0) := resize(arg, arg'length + 1);
        variable digits: string(1 to arg'length + 2);
        variable i: natural := digits'high;
    begin
        if is_x(arg) then
            -- as to_integer gives for a metavalue
            return "0";
        end if;
        if arg(arg'left) = '1' then
            v := -v;
        end if;
        loop
            digits(i) := character'val(character'pos('0') +
                                       to_integer(v rem 10));
            i := i - 1;
            v := v / 10;
            exit when v = 0;
        end loop;
        if arg(arg'left) = '1' then
            digits(i) := '-';
            i := i - 1;
        end if;
        return digits(i + 1 to digits'high);
    end function t_dstring;

    procedure finish_simulation is
    begin
        assert False report "End of Simulation" severity Failure;
    end procedure finish_simulation;
"""

    if fixed:
        result += """

    function t_rjust (s: string; width: natural) return string is
        constant pad: string(1 to width) := (others => ' ');
    begin
        if s'length >= width then
            return s;
        end if;
        return pad(1 to width - s'length) & s;
    end function t_rjust;

    -- digits: the decimal digits of a value times 10**(places - extra);
    -- the value with places decimal places
    function t_fpoint (digits: string; places, extra: natural)
        return string is
        constant zeros: string(1 to maximum(places + 1, extra)) :=
            (others => '0');
        constant full: string := digits & zeros(1 to extra);
        constant padded: string :=
            zeros(1 to maximum(places + 1 - full'length, 0)) & full;
    begin
        if places = 0 then
            return padded;
        end if;
        return padded(padded'left to padded'right - places) & "." &
            padded(padded'right - places + 1 to padded'right);
    end function t_fpoint;

    function t_fstring (arg: sfixed; precision: integer; width: natural)
        return string is
        -- the exact value has one decimal place per fraction bit
        constant places: natural := maximum(-arg'low, 0);
        constant lshift: natural := maximum(arg'low, 0);
        -- the magnitude times 10**places (5 < 2**3 a place)
        constant size: natural := arg'length + 3 * places + lshift + 2;
        variable raw: signed(arg'length downto 0);
        variable mag, unit, rest: unsigned(size - 1 downto 0);
        variable p, extra: natural;
    begin
        if is_x(to_slv(arg)) then
            -- as t_dstring gives for a metavalue
            return t_rjust("0", width);
        end if;
        raw := resize(signed(to_slv(arg)), arg'length + 1);
        if raw(raw'left) = '1' then
            raw := -raw;
        end if;
        mag := resize(unsigned(raw), size);
        for i in 1 to places loop
            mag := resize(mag * 5, size);
        end loop;
        mag := shift_left(mag, lshift);
        p := places;
        extra := 0;
        if precision >= 0 and precision < places then
            unit := to_unsigned(1, size);
            for i in 1 to places - precision loop
                unit := resize(unit * 10, size);
            end loop;
            rest := mag rem unit;
            mag := mag / unit;
            if shift_left(rest, 1) > unit or
                (shift_left(rest, 1) = unit and mag(0) = '1') then
                mag := mag + 1;
            end if;
            p := precision;
        elsif precision > places then
            p := precision;
            extra := precision - places;
        end if;
        if arg(arg'left) = '1' then
            return t_rjust("-" &
                t_fpoint(t_dstring(signed('0' & mag)), p, extra), width);
        end if;
        return t_rjust(t_fpoint(t_dstring(signed('0' & mag)), p, extra),
                       width);
    end function t_fstring;

    function my_resize (
        arg                     : UNRESOLVED_sfixed;          -- input
        constant left_index     : INTEGER;  -- integer portion
        constant right_index    : INTEGER;  -- size of fraction
        constant overflow_style : fixed_overflow_style_type := fixed_overflow_style;
        constant round_style    : fixed_round_style_type    := fixed_round_style)
        return UNRESOLVED_sfixed
    is
        constant arghigh : INTEGER := arg'high;
        constant arglow  : INTEGER := arg'low;
        variable result  : UNRESOLVED_sfixed(left_index downto right_index) :=
            (others => '0');
    begin  -- resize
        if (right_index > arghigh) and   -- return top zeros
            (round_style = fixed_round) and
            (right_index /= arghigh+1) then
            result := (others => '0');
        else
            result := resize(arg, left_index, right_index, overflow_style,
                             round_style);
        end if;
        return result;
    end function my_resize;

    function my_resize (
        arg                     : UNRESOLVED_sfixed;  -- input
        size_res                : UNRESOLVED_sfixed;  -- for size only
        constant overflow_style : fixed_overflow_style_type := fixed_overflow_style;
        constant round_style    : fixed_round_style_type    := fixed_round_style)
        return UNRESOLVED_sfixed
    is
        variable result : UNRESOLVED_sfixed (size_res'high downto size_res'low);
    begin
        result := my_resize (arg            => arg,
                             left_index     => size_res'high,
                             right_index    => size_res'low,
                             round_style    => round_style,
                             overflow_style => overflow_style);
        return result;
    end function my_resize;

    function bool (arg: sfixed) return boolean is
    begin
        return arg /= 0;
    end function bool;

    function floor (arg: sfixed) return sfixed is
        constant left_index:    integer := maximum(arg'left, 1); 
        variable result:    sfixed(left_index downto 0);
    begin
        result := my_resize(arg, result'left, result'right, fixed_overflow_style,
                            fixed_truncate);
        return result;
    end function floor;

    function t_floordiv (a, b: sfixed) return sfixed is
        constant low: integer := minimum(a'low, b'low);
        constant width: natural := maximum(a'high, b'high) - low + 2;
        variable result: sfixed(maximum(a'high - b'low + 1, 1) downto 0);
        variable n, d, q: signed(width - 1 downto 0);
    begin
        if b = 0 then
            -- saturated, as the division by zero
            return floor(a / b);
        end if;
        n := shift_left(resize(signed(to_slv(a)), width), a'low - low);
        d := shift_left(resize(signed(to_slv(b)), width), b'low - low);
        q := t_floordiv(n, d);
        result := to_sfixed(std_logic_vector(resize(q, result'length)),
                            result'high, 0);
        return result;
    end function t_floordiv;

    function t_floordiv (a: sfixed; b: integer) return sfixed is
    begin
        return t_floordiv(a, to_sfixed(b, a'high, a'low));
    end function t_floordiv;

    function t_floordiv (a: integer; b: sfixed) return sfixed is
    begin
        return t_floordiv(to_sfixed(a, b'high, b'low), b);
    end function t_floordiv;

    function t_floordiv (a: sfixed; b: real) return sfixed is
    begin
        return t_floordiv(a, c_r2f(b, a'high, a'low, fixed_saturate,
                                   fixed_round));
    end function t_floordiv;

    function t_floordiv (a: real; b: sfixed) return sfixed is
    begin
        return t_floordiv(c_r2f(a, b'high, b'low, fixed_saturate,
                                fixed_round), b);
    end function t_floordiv;

    function swap(arg: sfixed) return sfixed is
        variable result: sfixed(arg'range);
    begin
        -- to_slv and to_sfixed, not type casts: the low index of an
        -- sfixed with a fraction is negative
        result := to_sfixed(swap(to_slv(arg)), arg'high, arg'low);
        return result;
    end function swap;

    function c_l2f (arg: std_logic; high: integer; low: integer) return sfixed is
        constant r_high: integer := maximum(high, 1);
        constant r_low: integer := minimum(low, 0);
        variable result: sfixed(r_high downto r_low);
    begin
        result := (others => '0');
        result(0) := arg;
        return result;
    end function c_l2f;

    -- to_sfixed of a real rounds through the guard bits of the
    -- magnitude: the bits below are dropped, so -50.52 steps become the
    -- tie -50.5 and round to even (-50, not -51), and truncation goes
    -- toward zero. As the technical note "Correction of VHDL 2008
    -- fixed-point library" does for resize (my_resize), the real is
    -- first rounded here, exactly: a multiple of 2**low, which to_sfixed
    -- then keeps, saturating or wrapping it as asked.
    function c_r2f (arg: real; high: integer; low: integer;
                    overflow_style: fixed_overflow_style_type;
                    round_style: fixed_round_style_type) return sfixed is
        variable scaled, n: real;
    begin
        scaled := arg * 2.0 ** (-low);
        n := floor(scaled);
        if round_style = fixed_round then
            -- to the nearest, ties to even
            if scaled - n > 0.5 or
                (scaled - n = 0.5 and floor(n / 2.0) * 2.0 /= n) then
                n := n + 1.0;
            end if;
        end if;
        return to_sfixed(n * 2.0 ** low, high, low, overflow_style,
                         round_style);
    end function c_r2f;

    function c_i2f (arg: integer;
                    high: integer;
                    low: integer;
                    overflow_style : fixed_overflow_style_type := fixed_overflow_style;
                    round_style    : fixed_round_style_type    := fixed_round_style
                    ) return sfixed is
    begin
        return my_resize(to_sfixed(c_i2s(arg)), high, low, overflow_style, round_style);
    end function c_i2f;

    function c_f2u (arg: sfixed; size: natural) return unsigned is
        constant left_index  : INTEGER := arg'high;
        constant right_index : INTEGER := arg'low;
        variable xarg        : UNRESOLVED_sfixed(left_index+1 downto right_index);
        variable result      : UNRESOLVED_ufixed(left_index downto right_index);
    begin
        if arg'length < 1 then
          return to_unsigned(result, size);
        end if;
        xarg   := abs(arg);
        result := UNRESOLVED_ufixed (xarg (left_index downto right_index));
        -- the fraction is dropped, as uintba(f) does in simulation
        return to_unsigned(result, size, fixed_saturate, fixed_truncate);
    end function c_f2u;

    function c_f2s (arg: sfixed; size: natural) return signed is
    begin
        -- the fraction is dropped, as sintba(f) does in simulation
        return to_signed(arg, size, fixed_saturate, fixed_truncate);
    end function c_f2s;

    function c_f2f (arg: sfixed;
                    high: integer;
                    low: integer;
                    overflow_style : fixed_overflow_style_type := fixed_overflow_style;
                    round_style    : fixed_round_style_type    := fixed_round_style
                    ) return sfixed is
    begin
        return my_resize(arg, high, low, overflow_style, round_style);
    end function c_f2f;

    function c_u2f (arg: unsigned;
                    high: integer;
                    low: integer;
                    overflow_style : fixed_overflow_style_type := fixed_overflow_style;
                    round_style    : fixed_round_style_type    := fixed_round_style
                    ) return sfixed is
    begin
        return my_resize(to_sfixed(to_ufixed(arg)), high, low, overflow_style, round_style);
    end function c_u2f;

    function c_s2f (arg: signed;
                    high: integer;
                    low: integer;
                    overflow_style : fixed_overflow_style_type := fixed_overflow_style;
                    round_style    : fixed_round_style_type    := fixed_round_style
                    ) return sfixed is
    begin
        return my_resize(to_sfixed(arg), high, low, overflow_style, round_style);
    end function c_s2f;

    function t_i2f (arg: integer; high: integer; low: integer) return sfixed is
    begin
        return my_resize(to_sfixed(c_i2s(arg)), high, low, fixed_wrap, fixed_truncate);
    end function t_i2f;

    function t_u2f (arg: unsigned; high: integer; low: integer) return sfixed is
    begin
        return my_resize(to_sfixed(to_ufixed(arg)),
                         high, low, fixed_wrap, fixed_truncate);
    end function t_u2f;

    function t_s2f (arg: signed; high: integer; low: integer) return sfixed is
    begin
        return my_resize(to_sfixed(arg), high, low, fixed_wrap, fixed_truncate);
    end function t_s2f;

    function t_f2f (arg: sfixed; high: integer; low: integer) return sfixed is
    begin
        return my_resize(arg, high, low, fixed_wrap, fixed_truncate);
    end function t_f2f;

    function t_f2u (arg: sfixed; size: natural) return unsigned is
        constant left_index  : INTEGER := arg'high;
        constant right_index : INTEGER := arg'low;
        variable result      : UNRESOLVED_ufixed(left_index downto right_index);
    begin
        if arg'length < 1 then
          return to_unsigned(result, size);
        end if;
        result := UNRESOLVED_ufixed (arg);
        return to_unsigned(result, size, fixed_wrap, fixed_truncate);
    end function t_f2u;

    function t_f2s (arg: sfixed; size: natural) return signed is
    begin
        return to_signed(arg, size + 1, fixed_wrap, fixed_truncate)(size-1 downto 0);
    end function t_f2s;

    function c_u2r (arg: unsigned) return real is
    begin
        return to_real(to_ufixed(arg));
    end function c_u2r;

    function c_s2r (arg: signed) return real is
    begin
        return to_real(to_sfixed(arg));
    end function c_s2r;

    function c_str2f (value: std_logic_vector) return sfixed is
    begin
        return c_str2f(value, value'length - 1, 0);
    end function c_str2f;

    function c_str2f (value: std_logic_vector; high: integer; low: integer)
            return sfixed is
        variable result : sfixed (high downto low) ;
    begin
        result := sfixed(value);
        return result;
    end function c_str2f;

    function tern_op(cond: boolean; if_true: sfixed; if_false: sfixed) return sfixed is
    begin
        if cond then
            return if_true;
        else
            return if_false;
        end if;
    end function tern_op;

    function slice (arg: sfixed) return sfixed is
        variable result : sfixed (arg'length -1 downto 0) ;
    begin
        result := arg;
        return sfixed(signed(result));
    end function slice;

"""
    result += """
end pck_myhdl_%(version)s;

"""
    result %= {'version': _shortversion}

    return result
