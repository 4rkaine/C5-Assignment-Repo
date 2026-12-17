"""Starter report templates. `[___]` marks a reading the radiologist must fill in."""
P = "[___]"


def _s(key, title, text=""):
    return {"key": key, "title": title, "default_text": text}


TEMPLATES = {
    "ct-brain": ("CT brain", "CT", [
        _s("technique", "Technique", "Non-contrast axial CT of the brain with multiplanar reformats."),
        _s("comparison", "Comparison", f"{P}"),
        _s("findings", "Findings", "\n".join([
            f"Brain parenchyma: {P}", f"Ventricles and sulci: {P}", f"Extra-axial spaces: {P}",
            f"Vascular structures: {P}", f"Calvarium and skull base: {P}", f"Paranasal sinuses and mastoids: {P}"])),
        _s("impression", "Impression", f"1. {P}")]),
    "ct-chest": ("CT chest", "CT", [
        _s("technique", "Technique", f"Axial CT of the chest. Contrast: {P}"),
        _s("comparison", "Comparison", P),
        _s("findings", "Findings", "\n".join([
            f"Lungs and airways: {P}", f"Pleura: {P}", f"Mediastinum and hila: {P}",
            f"Heart and great vessels: {P}", f"Chest wall and bones: {P}", f"Upper abdomen: {P}"])),
        _s("impression", "Impression", f"1. {P}")]),
    "ct-abd-pelvis": ("CT abdomen and pelvis", "CT", [
        _s("technique", "Technique", f"Axial CT of the abdomen and pelvis. Contrast: {P}"),
        _s("comparison", "Comparison", P),
        _s("findings", "Findings", "\n".join([
            f"Liver: {P}", f"Gallbladder and bile ducts: {P}", f"Pancreas: {P}", f"Spleen: {P}",
            f"Kidneys and adrenals: {P}", f"Bowel and mesentery: {P}", f"Bladder and pelvic organs: {P}",
            f"Vessels and lymph nodes: {P}", f"Bones and soft tissues: {P}"])),
        _s("impression", "Impression", f"1. {P}")]),
    "mr-brain": ("MRI brain", "MR", [
        _s("technique", "Technique", f"Multiplanar, multisequence MRI of the brain. Contrast: {P}"),
        _s("comparison", "Comparison", P),
        _s("findings", "Findings", "\n".join([
            f"Parenchyma and signal: {P}", f"Diffusion: {P}", f"Ventricles and extra-axial spaces: {P}",
            f"Flow voids and vessels: {P}", f"Pituitary, orbits and skull base: {P}", f"Sinuses and mastoids: {P}"])),
        _s("impression", "Impression", f"1. {P}")]),
    "mr-spine": ("MRI spine", "MR", [
        _s("technique", "Technique", f"Multiplanar MRI of the {P} spine."),
        _s("comparison", "Comparison", P),
        _s("findings", "Findings", "\n".join([
            f"Alignment and vertebral bodies: {P}", f"Discs by level: {P}", f"Spinal canal and cord / cauda equina: {P}",
            f"Neural foramina: {P}", f"Paraspinal soft tissues: {P}"])),
        _s("impression", "Impression", f"1. {P}")]),
    "mr-joint": ("MRI joint (knee / shoulder)", "MR", [
        _s("technique", "Technique", f"Multiplanar MRI of the {P}."),
        _s("comparison", "Comparison", P),
        _s("findings", "Findings", "\n".join([
            f"Ligaments and tendons: {P}", f"Cartilage and menisci / labrum: {P}", f"Bones and marrow: {P}",
            f"Joint effusion and synovium: {P}", f"Surrounding soft tissues: {P}"])),
        _s("impression", "Impression", f"1. {P}")]),
    "xr-chest": ("X-ray chest", "XR", [
        _s("technique", "Technique", f"{P} view(s) of the chest."),
        _s("comparison", "Comparison", P),
        _s("findings", "Findings", "\n".join([
            f"Lungs and pleura: {P}", f"Heart and mediastinum: {P}", f"Hila: {P}", f"Bones and soft tissues: {P}",
            f"Lines, tubes and devices: {P}"])),
        _s("impression", "Impression", f"1. {P}")]),
    "xr-general": ("X-ray (general)", "XR", [
        _s("technique", "Technique", f"{P} view(s) of the {P}."),
        _s("comparison", "Comparison", P),
        _s("findings", "Findings", f"Bones and alignment: {P}\nJoints: {P}\nSoft tissues: {P}"),
        _s("impression", "Impression", f"1. {P}")]),
    "us-abdomen": ("Ultrasound abdomen", "US", [
        _s("technique", "Technique", "Real-time grayscale and Doppler ultrasound of the abdomen."),
        _s("comparison", "Comparison", P),
        _s("findings", "Findings", "\n".join([
            f"Liver: {P}", f"Gallbladder and bile ducts: {P}", f"Pancreas: {P}", f"Spleen: {P}",
            f"Kidneys: {P}", f"Aorta and IVC: {P}", f"Free fluid: {P}"])),
        _s("impression", "Impression", f"1. {P}")]),
    "us-general": ("Ultrasound (general)", "US", [
        _s("technique", "Technique", f"Ultrasound of the {P}."),
        _s("comparison", "Comparison", P),
        _s("findings", "Findings", f"{P}"),
        _s("impression", "Impression", f"1. {P}")]),
    "mg-screening": ("Mammogram screening", "MG", [
        _s("technique", "Technique", f"Bilateral screening mammography, {P} views."),
        _s("comparison", "Comparison", P),
        _s("findings", "Findings", f"Breast density: {P}\nRight breast: {P}\nLeft breast: {P}\nAxillae: {P}"),
        _s("impression", "Impression", f"BI-RADS category: {P}\nRecommendation: {P}")]),
}

# procedure code -> template key
PROCEDURE_TEMPLATES = {
    "CT-BRAIN": "ct-brain", "CT-BRAIN-C": "ct-brain", "CT-CHEST": "ct-chest",
    "CT-ABD-PELV": "ct-abd-pelvis", "CT-CAP": "ct-abd-pelvis", "CT-SPINE-L": "ct-abd-pelvis",
    "MR-BRAIN": "mr-brain", "MR-BRAIN-C": "mr-brain", "MR-SPINE-L": "mr-spine",
    "MR-KNEE": "mr-joint", "MR-SHOULDER": "mr-joint",
    "XR-CHEST": "xr-chest", "XR-ABD": "xr-general", "XR-SPINE-L": "xr-general", "XR-HAND": "xr-general", "XR-KNEE": "xr-general",
    "US-ABD": "us-abdomen", "US-PELV": "us-general", "US-OBS": "us-general", "US-NECK": "us-general",
    "MG-SCREEN": "mg-screening",
}
