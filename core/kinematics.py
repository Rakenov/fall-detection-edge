import numpy as np

class KinematicCalculator:
    """
    Calcula variables cinemáticas y ángulos posturales a partir de 
    coordenadas corporales normalizadas (x, y, z).
    """

    @staticmethod
    def calculate_spine_angle(shoulder, hip):
        """
        Calcula el ángulo (en grados) del vector espinal respecto al plano horizontal.
        90° = completamente erguido (de pie / sentado recto).
        0° a 30° = cuerpo horizontal (acostado / caído en el suelo).
        """
        # Vector entre hombro y cadera
        delta_x = hip[0] - shoulder[0]
        delta_y = hip[1] - shoulder[1]  # En OpenCV el eje Y crece hacia abajo

        # Ángulo con respecto a la horizontal
        angle_rad = np.arctan2(abs(delta_y), abs(delta_x))
        angle_deg = np.degrees(angle_rad)
        return float(angle_deg)

    @staticmethod
    def calculate_vertical_velocity(current_hip_y, previous_hip_y, delta_time):
        """
        Calcula la velocidad de descenso del centro de masa (cadera).
        Valores positivos altos indican una caída rápida hacia el piso.
        """
        if delta_time <= 0:
            return 0.0
        # Descenso en píxeles normalizados por segundo
        velocity = (current_hip_y - previous_hip_y) / delta_time
        return float(velocity)