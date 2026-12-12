using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using Accessibility;

public class PracticeAccessibility {
    [DllImport("oleacc.dll")]
    static extern int AccessibleObjectFromWindow(IntPtr hwnd, uint id, ref Guid iid,
        [MarshalAs(UnmanagedType.Interface)] out IAccessible node);

    [DllImport("oleacc.dll")]
    static extern int AccessibleChildren(IAccessible node, int start, int count,
        [Out, MarshalAs(UnmanagedType.LPArray, SizeParamIndex=2)] object[] children, out int returned);

    public static string[][] Read(IntPtr hwnd) {
        Guid iid = typeof(IAccessible).GUID;
        IAccessible root;
        Marshal.ThrowExceptionForHR(AccessibleObjectFromWindow(hwnd, 0xfffffffc, ref iid, out root));
        var rows = new List<string[]>();
        Walk(root, "", rows, 0);
        return rows.ToArray();
    }

    static void Walk(IAccessible node, string path, List<string[]> rows, int depth) {
        if (node == null || depth > 24 || rows.Count > 12000) return;
        if (Convert.ToInt32(node.get_accRole(0)) == 41) {
            string text = node.get_accName(0);
            if (!String.IsNullOrWhiteSpace(text)) rows.Add(new[] {path, text});
        }
        var children = new object[node.accChildCount];
        int count;
        if (children.Length == 0 || AccessibleChildren(node, 0, children.Length, children, out count) < 0) return;
        for (int index = 0; index < count; index++)
            Walk(children[index] as IAccessible, path + "/" + index, rows, depth + 1);
    }
}
