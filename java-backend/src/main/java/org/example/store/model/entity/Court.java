package org.example.store.model.entity;

import jakarta.persistence.*;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotBlank;
import lombok.*;
import org.example.store.model.base.BaseEntity;

@Entity
@Table(name = "courts")
@Getter
@Setter
@NoArgsConstructor
@AllArgsConstructor
@Builder
public class Court extends BaseEntity {
    @Column(name = "court_name", nullable = false, length = 100)
    @NotBlank(message = "Court name is required.")
    private String name;

    @Column(name = "sport_type", nullable = false, length = 50)
    @NotBlank(message = "Sport type is required.")
    private String sportType;

    @Column(name = "location", length = 255)
    private String location;

    @Column(name = "capacity", nullable = false)
    @Min(value = 1, message = "Capacity must be at least 1.")
    @Builder.Default
    private Integer capacity = 1;

    @Column(name = "active", nullable = false)
    @Builder.Default
    private Boolean active = true;
}
