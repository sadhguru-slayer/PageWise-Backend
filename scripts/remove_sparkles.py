import os

# 1. frontend/src/app/page.jsx
with open('frontend/src/app/page.jsx', 'r', encoding='utf-8') as f:
    text = f.read()
text = text.replace("  Sparkles,\n", "")
text = text.replace('<Sparkles className="w-3.5 h-3.5" /> Early Pilot Program Active · ₹0 Full Access', '<span className="w-1.5 h-1.5 rounded-full bg-[#C88A58] inline-block animate-pulse" /> Early Pilot Program Active · ₹0 Full Access')
text = text.replace('<Sparkles className="w-4 h-4" />', '<Zap className="w-4 h-4" />')
text = text.replace('<Sparkles className="w-3 h-3" /> Transparent, Fair Pricing', '<Shield className="w-3.5 h-3.5" /> Transparent, Fair Pricing')
with open('frontend/src/app/page.jsx', 'w', encoding='utf-8', newline='\n') as f:
    f.write(text)

# 2. frontend/src/app/features/page.jsx
with open('frontend/src/app/features/page.jsx', 'r', encoding='utf-8') as f:
    text = f.read()
text = text.replace("  Sparkles,\n", "")
text = text.replace("icon: Sparkles,", "icon: Zap,")
with open('frontend/src/app/features/page.jsx', 'w', encoding='utf-8', newline='\n') as f:
    f.write(text)

# 3. frontend/src/app/pricing/page.jsx
with open('frontend/src/app/pricing/page.jsx', 'r', encoding='utf-8') as f:
    text = f.read()
text = text.replace("import { Check, Sparkles, Shield, ArrowRight, HelpCircle }", "import { Check, Shield, ArrowRight, HelpCircle, BadgeCheck }")
text = text.replace('<Sparkles className="w-3.5 h-3.5" /> Fair &amp; Transparent', '<BadgeCheck className="w-3.5 h-3.5" /> Fair &amp; Transparent')
with open('frontend/src/app/pricing/page.jsx', 'w', encoding='utf-8', newline='\n') as f:
    f.write(text)

# 4. frontend/src/app/blog/[slug]/page.jsx
with open('frontend/src/app/blog/[slug]/page.jsx', 'r', encoding='utf-8') as f:
    text = f.read()
text = text.replace("  Sparkles,\n", "  Zap,\n")
text = text.replace('<Sparkles className="w-4 h-4" /> Try It In The Live Canvas', '<Zap className="w-4 h-4" /> Try It In The Live Canvas')
with open('frontend/src/app/blog/[slug]/page.jsx', 'w', encoding='utf-8', newline='\n') as f:
    f.write(text)

# 5. frontend/src/app/blog/page.jsx
with open('frontend/src/app/blog/page.jsx', 'r', encoding='utf-8') as f:
    text = f.read()
text = text.replace("  Sparkles,\n", "")
with open('frontend/src/app/blog/page.jsx', 'w', encoding='utf-8', newline='\n') as f:
    f.write(text)

# 6. frontend/src/app/login/page.jsx
with open('frontend/src/app/login/page.jsx', 'r', encoding='utf-8') as f:
    text = f.read()
text = text.replace("  Sparkles,\n", "")
with open('frontend/src/app/login/page.jsx', 'w', encoding='utf-8', newline='\n') as f:
    f.write(text)

# 7. frontend/src/app/admin-290123-7234878/page.jsx
with open('frontend/src/app/admin-290123-7234878/page.jsx', 'r', encoding='utf-8') as f:
    text = f.read()
text = text.replace("  Sparkles,\n", "")
with open('frontend/src/app/admin-290123-7234878/page.jsx', 'w', encoding='utf-8', newline='\n') as f:
    f.write(text)

# 8. frontend/src/app/admin-290123-7234878/components/BlogTab.jsx
with open('frontend/src/app/admin-290123-7234878/components/BlogTab.jsx', 'r', encoding='utf-8') as f:
    text = f.read()
text = text.replace("  Sparkles,\n", "")
with open('frontend/src/app/admin-290123-7234878/components/BlogTab.jsx', 'w', encoding='utf-8', newline='\n') as f:
    f.write(text)

# 9. frontend/src/components/layout/AuthShowcasePanel.jsx
with open('frontend/src/components/layout/AuthShowcasePanel.jsx', 'r', encoding='utf-8') as f:
    text = f.read()
text = text.replace("  Sparkles,\n", "")
with open('frontend/src/components/layout/AuthShowcasePanel.jsx', 'w', encoding='utf-8', newline='\n') as f:
    f.write(text)

# 10. frontend/src/components/resume-builder/ResumeHeaderEditor.jsx
with open('frontend/src/components/resume-builder/ResumeHeaderEditor.jsx', 'r', encoding='utf-8') as f:
    text = f.read()
text = text.replace('import { Code, Eye, Sparkles } from "lucide-react";', 'import { Code, Eye } from "lucide-react";')
with open('frontend/src/components/resume-builder/ResumeHeaderEditor.jsx', 'w', encoding='utf-8', newline='\n') as f:
    f.write(text)

# 11. frontend/src/components/resume-builder/WiserAnalysisPanel.jsx
with open('frontend/src/components/resume-builder/WiserAnalysisPanel.jsx', 'r', encoding='utf-8') as f:
    text = f.read()
text = text.replace("  Sparkles,\n", "  Zap,\n  CheckCircle,\n")
text = text.replace('<Sparkles className="w-3.5 h-3.5" />', '<Zap className="w-3.5 h-3.5" />')
text = text.replace('<Sparkles className="w-3 h-3 text-[#D49A6A]" />', '<Zap className="w-3 h-3 text-[#D49A6A]" />')
text = text.replace('<Sparkles className="w-2.5 h-2.5" />', '<CheckCircle className="w-2.5 h-2.5" />')
with open('frontend/src/components/resume-builder/WiserAnalysisPanel.jsx', 'w', encoding='utf-8', newline='\n') as f:
    f.write(text)

print("All Sparkles icons removed across codebase successfully!")
